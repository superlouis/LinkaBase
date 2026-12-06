"""Project-admin access to encrypted KeePass vaults stored as SQLite blobs."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
from io import BytesIO
import hmac
import os
import re
from uuid import uuid4

from pykeepass import PyKeePass, create_database

from auth import require
from store import db

SECRET_TAGS = ('dev', 'staging', 'prod')
SECRET_CATEGORIES = ('Password', 'Credentials', 'API key', 'Note', 'URL', 'Other')
DEFAULT_CATEGORY = 'Other'
CATEGORY_FIELD = 'Linkabase Category'
MAX_NAME = 120
MAX_VALUE = 16_384
MAX_ENTRIES = 500


class VaultUnavailable(RuntimeError):
    """The vault is unconfigured or cannot be opened or written."""


@dataclass(frozen=True)
class SecretSummary:
    id: str
    name: str
    tag: str
    category: str


def _master_key():
    value = os.environ.get('LINKABASE_SECRETS_KEY', '')
    if not value:
        raise VaultUnavailable('Project vaults are disabled. Configure LINKABASE_SECRETS_KEY on the server.')
    if not re.fullmatch(r'[0-9a-fA-F]{64}', value):
        raise VaultUnavailable('The configured vault key must contain 64 hexadecimal characters.')
    return bytes.fromhex(value)


def _vault_password(key, project, vault_id):
    context = f'linkabase/project-vault/v1/{project}/{vault_id}'.encode('utf-8')
    return hmac.digest(key, context, 'sha256').hex()


@contextmanager
def _vault(token, project, *, write=False, create=False):
    require(token, project, 'admin')
    key = _master_key()
    with closing(db()) as connection, connection:
        if write:
            connection.execute('BEGIN IMMEDIATE')
            require(token, project, 'admin')
        if not connection.execute('SELECT 1 FROM projects WHERE id=?', (project,)).fetchone():
            raise ValueError('Project not found.')
        record = connection.execute(
            'SELECT vault_id,encrypted FROM project_secret_vaults WHERE project=?', (project,)
        ).fetchone()

        if not record and not create:
            yield None
            return

        vault_id = record['vault_id'] if record else uuid4().hex
        password = _vault_password(key, project, vault_id)
        try:
            if record:
                vault = PyKeePass(BytesIO(record['encrypted']), password=password)
            else:
                vault = create_database(BytesIO(), password=password)
        except Exception:
            raise VaultUnavailable('The project vault could not be opened. Check the configured key and vault backup.') from None

        yield vault
        if write:
            output = BytesIO()
            try:
                vault.save(output)
            except Exception:
                raise VaultUnavailable('The project vault could not be saved.') from None
            if record:
                connection.execute('UPDATE project_secret_vaults SET encrypted=? WHERE project=?', (output.getvalue(), project))
            else:
                connection.execute(
                    'INSERT INTO project_secret_vaults(project,vault_id,encrypted) VALUES (?,?,?)',
                    (project, vault_id, output.getvalue()),
                )


def _valid_text(value, limit, message):
    if not isinstance(value, str) or not value or len(value) > limit:
        raise ValueError(message)
    for char in value:
        point = ord(char)
        if not (point in (9, 10, 13) or 0x20 <= point <= 0xD7FF or 0xE000 <= point <= 0xFFFD or point >= 0x10000):
            raise ValueError('Use text without unsupported control characters.')


def _fields(name, tag):
    if not isinstance(name, str):
        raise ValueError('Enter a secret name.')
    name = name.strip()
    _valid_text(name, MAX_NAME, f'Enter a secret name up to {MAX_NAME} characters.')
    if tag not in SECRET_TAGS:
        raise ValueError('Choose dev, staging, or prod.')
    return name


def _entry(vault, secret_id):
    if vault is not None:
        for entry in vault.entries:
            if str(entry.uuid) == secret_id:
                return entry
    raise ValueError('Secret not found in this project.')


def _validate_category(category):
    if category not in SECRET_CATEGORIES:
        raise ValueError('Choose a valid secret category.')


def list_secrets(token, project):
    with _vault(token, project) as vault:
        if vault is None:
            return []
        try:
            entries = []
            for entry in vault.entries:
                tags = entry.tags
                if len(tags) != 1 or tags[0] not in SECRET_TAGS:
                    raise VaultUnavailable('The project vault contains an unsupported environment tag.')
                category = entry.get_custom_property(CATEGORY_FIELD)
                if category not in SECRET_CATEGORIES:
                    category = DEFAULT_CATEGORY
                entries.append(SecretSummary(str(entry.uuid), entry.title, tags[0], category))
            return sorted(entries, key=lambda entry: (entry.name.casefold(), entry.tag, entry.id))
        except (AttributeError, TypeError):
            raise VaultUnavailable('The project vault contains unsupported entries.') from None


def reveal_secret(token, project, secret_id):
    with _vault(token, project) as vault:
        entry = _entry(vault, secret_id)
        require(token, project, 'admin')
        return entry.password


def create_secret(token, project, name, tag, value, *, category=DEFAULT_CATEGORY):
    with _vault(token, project, write=True, create=True) as vault:
        name = _fields(name, tag)
        _validate_category(category)
        _valid_text(value, MAX_VALUE, f'Enter a secret value up to {MAX_VALUE:,} characters.')
        if len(vault.entries) >= MAX_ENTRIES:
            raise ValueError(f'This project vault has reached its {MAX_ENTRIES}-secret limit.')
        entry = vault.add_entry(vault.root_group, name, '', value, tags=[tag], force_creation=True)
        entry.set_custom_property(CATEGORY_FIELD, category)
        return str(entry.uuid)


def edit_secret(token, project, secret_id, name, tag, replacement=None, *, category=None):
    with _vault(token, project, write=True) as vault:
        entry = _entry(vault, secret_id)
        name = _fields(name, tag)
        if category is not None:
            _validate_category(category)
            entry.set_custom_property(CATEGORY_FIELD, category)
        if replacement is not None:
            _valid_text(replacement, MAX_VALUE, f'Enter a secret value up to {MAX_VALUE:,} characters.')
            entry.password = replacement
        entry.title = name
        entry.tags = [tag]


def delete_secret(token, project, secret_id):
    with _vault(token, project, write=True) as vault:
        entry = _entry(vault, secret_id)
        vault.delete_entry(entry)
