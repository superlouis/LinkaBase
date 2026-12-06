"""Exercise encrypted persistence and the project vault's normal UI entry points."""
import _bootstrap
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pykeepass import PyKeePass
from pykeepass.exceptions import CredentialsError
from streamlit.testing.v1 import AppTest

with TemporaryDirectory() as workspace:
    os.environ['WORKSPACE_DIR'] = workspace
    from auth import create_user, init_auth, login
    from project_archive import _read_archive, export_project, import_project
    from project_secrets import (
        CATEGORY_FIELD, VaultUnavailable, _vault_password, create_secret, delete_secret, edit_secret, list_secrets, reveal_secret,
    )
    from projects import create_project, delete_project
    from store import execute, init, rows
    from notes import init_notes

    def rejects(error, call, *args):
        try:
            call(*args)
        except error:
            return
        raise AssertionError(f'{call.__name__} should raise {error.__name__}')

    init()
    init_auth()
    init_notes()
    create_user('Owner', 'owner@example.test', 'owner-test-password', bootstrap=True)
    owner = login('owner@example.test', 'owner-test-password')
    delegate_id = create_user('Delegate', 'delegate@example.test', 'delegate-test-password')
    delegate = login('delegate@example.test', 'delegate-test-password')
    writer_id = create_user('Writer', 'writer@example.test', 'writer-test-password')
    writer = login('writer@example.test', 'writer-test-password')
    create_project(owner, 'Alpha', 'AA')
    create_project(owner, 'Beta', 'BB')
    execute('INSERT INTO memberships VALUES (?,?,?)', (delegate_id, 'AA', 'admin'))
    execute('INSERT INTO memberships VALUES (?,?,?)', (writer_id, 'AA', 'write'))
    os.environ.pop('LINKABASE_SECRETS_KEY', None)
    rejects(VaultUnavailable, list_secrets, owner, 'AA')

    key = '2f' * 32
    os.environ['LINKABASE_SECRETS_KEY'] = key
    assert not list_secrets(owner, 'AA')
    assert not rows('SELECT project FROM project_secret_vaults')
    rejects(ValueError, create_secret, owner, 'AA', 'Unsupported', 'test', 'ignored-value')
    rejects(ValueError, create_secret, owner, 'AA', 'No value', 'dev', '')
    assert not rows('SELECT project FROM project_secret_vaults')

    original = 'demo-original-secret-5bc925'
    entry_id = create_secret(delegate, 'AA', 'Service token', 'prod', original)
    assert reveal_secret(owner, 'AA', entry_id) == original
    entry = list_secrets(delegate, 'AA')[0]
    assert (entry.id, entry.name, entry.tag) == (entry_id, 'Service token', 'prod')
    assert original not in repr(entry)
    rejects(PermissionError, list_secrets, writer, 'AA')
    rejects(PermissionError, reveal_secret, writer, 'AA', entry_id)
    rejects(PermissionError, delete_secret, writer, 'AA', entry_id)
    rejects(PermissionError, list_secrets, delegate, 'BB')
    rejects(ValueError, reveal_secret, owner, 'BB', entry_id)
    rejects(ValueError, delete_secret, owner, 'BB', entry_id)

    record = rows('SELECT vault_id,encrypted FROM project_secret_vaults WHERE project=?', ('AA',))[0]
    blob = record['encrypted']
    assert original.encode() not in blob and b'Service token' not in blob
    assert original.encode() not in (Path(workspace) / 'work.sqlite').read_bytes()
    vault = PyKeePass(BytesIO(blob), password=_vault_password(bytes.fromhex(key), 'AA', record['vault_id']))
    assert vault.version[0] == 4 and vault.entries[0].password == original
    wrong_project_password = _vault_password(bytes.fromhex(key), 'BB', record['vault_id'])
    rejects(CredentialsError, lambda: PyKeePass(BytesIO(blob), password=wrong_project_password))
    with patch.dict(os.environ, {'LINKABASE_SECRETS_KEY': 'af' * 32}):
        rejects(VaultUnavailable, list_secrets, owner, 'AA')
        rejects(VaultUnavailable, create_secret, owner, 'AA', 'Test', 'dev', 'replacement')
    assert rows('SELECT encrypted FROM project_secret_vaults WHERE project=?', ('AA',))[0]['encrypted'] == blob
    vault.entries[0].delete_custom_property(CATEGORY_FIELD)
    legacy = BytesIO()
    vault.save(legacy)
    execute('UPDATE project_secret_vaults SET encrypted=? WHERE project=?', (legacy.getvalue(), 'AA'))
    assert list_secrets(owner, 'AA')[0].category == 'Other'

    with ThreadPoolExecutor(max_workers=2) as pool:
        writes = [pool.submit(create_secret, owner, 'BB', name, 'staging', 'test-value') for name in ('One', 'Two')]
        for write in writes:
            write.result()
    assert {entry.name for entry in list_secrets(owner, 'BB')} == {'One', 'Two'}
    edit_secret(owner, 'AA', entry_id, 'Service credential', 'staging')
    assert reveal_secret(owner, 'AA', entry_id) == original

    ui = AppTest.from_file(str(_bootstrap.PROJECT / 'src' / 'app.py'), default_timeout=40)
    ui.session_state.token = delegate
    ui.run()
    next(button for button in ui.sidebar.button if button.label == 'Secrets').click().run()
    assert not ui.exception and not ui.get('code')
    next(button for button in ui.button if button.label == 'New secret').click().run()
    value = next(field for field in ui.text_input if field.label == 'Secret value')
    assert value.proto.type == value.proto.PASSWORD
    next(field for field in ui.toggle if field.label == 'Multiline value').set_value(True).run()
    next(field for field in ui.text_input if field.label == 'Name').set_value('Browser credential')
    next(field for field in ui.selectbox if field.label == 'Environment' and field.options == ['dev', 'staging', 'prod']).set_value('prod')
    next(field for field in ui.selectbox if field.label == 'Category' and 'All categories' not in field.options).set_value('Note')
    multiline = '\nbrowser-demo-value-946\nsecond line\n'
    next(field for field in ui.text_area if field.label == 'Secret value').set_value(multiline)
    next(button for button in ui.button if button.label == 'Store secret').click().run()
    assert not ui.exception and not ui.get('code')
    next(field for field in ui.selectbox if field.label == 'Environment').set_value('prod').run()
    next(field for field in ui.selectbox if field.label == 'Category').set_value('URL').run()
    assert not any(button.label == 'Open' for button in ui.button)
    next(field for field in ui.selectbox if field.label == 'Category').set_value('Note').run()
    assert len([button for button in ui.button if button.label == 'Open']) == 1
    next(button for button in ui.button if button.label == 'Open').click().run()
    assert not ui.get('code')
    next(button for button in ui.button if button.label == 'Reveal value').click().run()
    assert ui.get('code')[0].proto.code_text == multiline
    next(button for button in ui.button if button.label == 'Hide value').click().run()
    assert not ui.get('code')
    next(button for button in ui.button if button.label == 'Edit').click().run()
    replacement = next(field for field in ui.text_input if field.label == 'Replacement value')
    assert replacement.value == ''
    replacement.set_value('new-browser-demo-value')
    next(field for field in ui.selectbox if field.label == 'Category' and 'All categories' not in field.options).set_value('Credentials')
    next(button for button in ui.button if button.label == 'Save secret').click().run()
    assert not ui.exception
    browser_entry = next(entry for entry in list_secrets(owner, 'AA') if entry.name == 'Browser credential')
    assert browser_entry.category == 'Credentials'
    browser_id = browser_entry.id
    assert reveal_secret(owner, 'AA', browser_id) == 'new-browser-demo-value'
    next(field for field in ui.selectbox if field.label == 'Category').set_value('Credentials').run()
    next(button for button in ui.button if button.label == 'Open').click().run()
    next(button for button in ui.button if button.label == 'Delete').click().run()
    next(button for button in ui.button if button.label == 'Delete secret').click().run()
    assert not ui.exception and {entry.id for entry in list_secrets(owner, 'AA')} == {entry_id}

    restricted = AppTest.from_file(str(_bootstrap.PROJECT / 'src' / 'app.py'), default_timeout=40)
    restricted.session_state.token = writer
    restricted.session_state.page = 'Secrets'
    restricted.run()
    assert not any(button.label == 'Secrets' for button in restricted.sidebar.button)
    assert not any(button.label == 'New secret' for button in restricted.button)
    assert not restricted.get('code')

    password = 'demo-transfer-password'
    encrypted = export_project(owner, 'AA', password)
    manifest, files = _read_archive(encrypted, password)
    assert 'project_secret_vaults' not in manifest and len(files) == 1
    import_project(owner, encrypted, password, 'CC')
    assert not list_secrets(owner, 'CC')
    delete_project(owner, 'AA')
    create_project(owner, 'New alpha', 'AA')
    assert not list_secrets(owner, 'AA')
    assert len(list_secrets(owner, 'BB')) == 2

print('PASS: KeePass encryption, role/project isolation, atomic vault updates, secret UI, and transfer boundaries')
