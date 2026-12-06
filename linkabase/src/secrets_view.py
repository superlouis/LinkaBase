"""Project vault UI. Secret values are rendered only on an explicit reveal."""
import streamlit as st

from project_secrets import (
    DEFAULT_CATEGORY, MAX_NAME, MAX_VALUE, SECRET_CATEGORIES, SECRET_TAGS, VaultUnavailable, create_secret,
    delete_secret, edit_secret, list_secrets, reveal_secret,
)

DIALOG_KEY = 'project_secret_dialog'


def close_secret_dialog():
    st.session_state.pop(DIALOG_KEY, None)


def _open_dialog(project, mode, entry_id=None):
    st.session_state[DIALOG_KEY] = (project, mode, entry_id)


def _secret_form(token, project, entry):
    subject = entry.id if entry else 'new'
    multiline = st.toggle('Multiline value', key=f'secret-multiline:{project}:{subject}',
                          help='Enable before entering a value with line breaks.')
    with st.form('secret-fields', clear_on_submit=True):
        name = st.text_input('Name', value=entry.name if entry else '', max_chars=MAX_NAME)
        environment, kind = st.columns(2)
        tag = environment.selectbox('Environment', SECRET_TAGS, index=SECRET_TAGS.index(entry.tag) if entry else 0)
        category = kind.selectbox('Category', SECRET_CATEGORIES,
                                  index=SECRET_CATEGORIES.index(entry.category if entry else DEFAULT_CATEGORY))
        label = 'Replacement value' if entry else 'Secret value'
        help_text = 'Leave blank to keep the saved value.' if entry else None
        if multiline:
            st.caption('Multiline text is visible while you enter it.')
            value = st.text_area(label, max_chars=MAX_VALUE, help=help_text)
        else:
            value = st.text_input(label, type='password', max_chars=MAX_VALUE, help=help_text)
        if st.form_submit_button('Save secret' if entry else 'Store secret', type='primary'):
            try:
                if entry:
                    edit_secret(token, project, entry.id, name, tag, replacement=value or None, category=category)
                else:
                    create_secret(token, project, name, tag, value, category=category)
            except (PermissionError, ValueError, VaultUnavailable) as error:
                st.error(str(error))
            else:
                close_secret_dialog()
                st.rerun()


def _secret_dialog(token, project, mode, entry):
    if mode == 'new':
        _secret_form(token, project, None)
        return

    st.text(entry.name)
    st.caption(f'{entry.tag} · {entry.category}')
    if mode == 'edit':
        _secret_form(token, project, entry)
    elif mode == 'delete':
        st.warning('Delete this secret from the active project vault?')
        with st.container(horizontal=True):
            if st.button('Delete secret', type='primary'):
                try:
                    delete_secret(token, project, entry.id)
                except (PermissionError, ValueError, VaultUnavailable) as error:
                    st.error(str(error))
                else:
                    close_secret_dialog()
                    st.rerun()
            if st.button('Cancel'):
                _open_dialog(project, 'view', entry.id)
                st.rerun()
    else:
        with st.container(horizontal=True):
            reveal = st.button('Reveal value', icon=':material/visibility:', type='primary')
            st.button('Edit', icon=':material/edit:', on_click=_open_dialog, args=(project, 'edit', entry.id))
            st.button('Delete', icon=':material/delete:', on_click=_open_dialog, args=(project, 'delete', entry.id))
        if reveal:
            try:
                value = reveal_secret(token, project, entry.id)
            except (PermissionError, ValueError, VaultUnavailable) as error:
                st.error(str(error))
            else:
                # Streamlit removes one leading and trailing newline from code blocks.
                st.code('\n' + value + '\n', language=None, wrap_lines=True)
                st.button('Hide value', icon=':material/visibility_off:')
        request = st.session_state.get(DIALOG_KEY)
        if request and request[1] != 'view':
            st.rerun()


def render_secrets(token, project):
    try:
        entries = list_secrets(token, project)
    except (PermissionError, ValueError, VaultUnavailable) as error:
        close_secret_dialog()
        st.title('Secrets')
        st.info(str(error))
        return

    with st.container(horizontal=True, vertical_alignment='center', horizontal_alignment='distribute', key='page_heading'):
        st.title('Secrets')
        st.button('New secret', type='primary', icon=':material/add:',
                  on_click=_open_dialog, args=(project, 'new'))
    st.caption('Encrypted project vault · Project admins only')
    if entries:
        search, environment, kind = st.columns([3, 2, 2])
        query = search.text_input('Search secrets', placeholder='Search by name…', key=f'secret-search:{project}')
        tag = environment.selectbox('Environment', ('All environments', *SECRET_TAGS), key=f'secret-tag:{project}')
        category = kind.selectbox('Category', ('All categories', *SECRET_CATEGORIES), key=f'secret-category:{project}')
        matching = [entry for entry in entries if query.casefold().strip() in entry.name.casefold()
                    and (tag == 'All environments' or entry.tag == tag)
                    and (category == 'All categories' or entry.category == category)]
        for entry in matching:
            with st.container(border=True, horizontal=True, vertical_alignment='center',
                              horizontal_alignment='distribute', key='secret_row_' + entry.id):
                st.text(entry.name)
                with st.container(width='content', horizontal=True, vertical_alignment='center'):
                    st.html(f'<span class="lb-secret-tag">{entry.category}</span>')
                    st.html(f'<span class="lb-secret-tag lb-secret-{entry.tag}">{entry.tag}</span>')
                    st.button('Open', key='open-secret:' + entry.id, type='tertiary',
                              on_click=_open_dialog, args=(project, 'view', entry.id))
        if not matching:
            st.info('No secrets match your filters.')
    else:
        with st.container(border=True):
            st.subheader('No secrets yet')
            st.caption('Add a secret and choose its environment.')

    request = st.session_state.get(DIALOG_KEY)
    if request and request[0] == project:
        _, mode, entry_id = request
        entry = next((item for item in entries if item.id == entry_id), None)
        if entry or mode == 'new':
            title = {'new': 'New secret', 'edit': 'Edit secret', 'delete': 'Delete secret', 'view': 'Project secret'}[mode]
            dialog = st.dialog(title, on_dismiss=close_secret_dialog)(_secret_dialog)
            dialog(token, project, mode, entry)
        else:
            close_secret_dialog()
            st.warning('This secret is no longer in the vault.')
