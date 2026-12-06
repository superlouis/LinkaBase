import streamlit as st
from store import *
from auth import *
from ui import THEMES
import sqlite3

def render_settings(token,user):
    st.title('Settings');st.caption('Manage your profile and appearance.')
    with st.container(border=True):
     st.subheader('Your profile')
     a,b=st.columns(2);a.text_input('Full name',value=user['name'],disabled=True);b.text_input('Email address',value=user['email'],disabled=True)
     st.caption('Super-admin' if user['site_admin'] else 'Project member')
    with st.container(border=True):
     st.subheader('Appearance');theme=st.selectbox('Theme',list(THEMES),index=list(THEMES).index(user['theme']) if user['theme'] in THEMES else 0)
     st.caption('Midnight is the default dark workspace design. Your theme preference applies across the app.')
     if st.button('Apply theme',type='primary'):execute('UPDATE users SET theme=? WHERE id=?',(theme,user['id']));st.rerun()
    with st.expander('Change your password'):
     with st.form('password'):
      old=st.text_input('Current password',type='password');new=st.text_input('New password (12+ characters)',type='password');confirm=st.text_input('Confirm new password',type='password')
      if st.form_submit_button('Change password'):
       try:
        verify=login(user['email'],old);logout(verify)
        if new!=confirm:raise ValueError('Passwords do not match.')
        hashed=password_hash(new)
        with db() as c:
         c.execute('UPDATE users SET password=? WHERE id=?',(hashed,user['id']));c.execute('DELETE FROM sessions WHERE user=?',(user['id'],))
        st.session_state.clear();st.rerun()
       except ValueError as e:st.error(str(e))

def render_admin(token,user,p):
    user=user_for(token)
    if not user or not (user['site_admin'] or (p and role_for(user,p)=='admin')):
     st.error('Administrator access required.');return
    st.title('Workspace administration' if user['site_admin'] else 'Project members');st.caption('Give each person exactly the access they need.')
    if user['site_admin']:
     with st.expander('＋ Create user'):
      with st.form('user'):
       name=st.text_input('Full name');email=st.text_input('Email');password=st.text_input('Initial password (12+ characters)',type='password')
       if st.form_submit_button('Create account',type='primary'):
        try:create_user(name,email,password);st.success('Account created. Assign project access below.')
        except (ValueError,sqlite3.IntegrityError) as e:st.error(str(e))
     st.subheader('Accounts')
     accounts=rows('SELECT id,name,email,active,site_admin FROM users ORDER BY name')
     st.dataframe([{'Name':a['name'],'Email':a['email'],'Role':'Super-admin' if a['site_admin'] else 'Project member','Active':bool(a['active'])} for a in accounts],hide_index=True,width='stretch')
     target=st.selectbox('Account to manage',[a['id'] for a in accounts],format_func=lambda id,accounts=accounts:next(a['email'] for a in accounts if a['id']==id))
     selected=next(a for a in accounts if a['id']==target)
     with st.expander('Workspace role'):
      st.caption('Super-admins can create projects and manage every project. Project admins receive access below, per project.')
      elevated=st.checkbox('Super-admin',value=bool(selected['site_admin']),key='super:'+target)
      if st.button('Save workspace role'):
       try:set_super_admin(token,target,elevated);st.rerun()
       except (ValueError,PermissionError) as e:st.error(str(e))
     if not selected['site_admin']:
      if st.button('Disable account' if selected['active'] else 'Enable account'):
       try:
        set_account_active(token,target,not selected['active'])
        st.rerun()
       except (ValueError,PermissionError) as error:st.error(str(error))
      with st.expander('Reset account password'):
       reset=st.text_input('New account password',type='password')
       if st.button('Reset password'):
        try:
         reset_account_password(token,target,reset)
         st.success('Password reset. Active sessions were signed out.')
        except (ValueError,PermissionError) as error:st.error(str(error))
    if p:
     render_project_access(token,p)


PROJECT_ROLES = {'read': 'Reader', 'write': 'Writer', 'admin': 'Project admin'}


def render_project_access(token, project):
    require(token, project, 'admin')
    st.subheader('Project access · ' + project)
    notice = st.session_state.pop('project_access_notice', None)
    if notice and notice[0] == project:
        st.success(notice[1])

    accounts = rows('''SELECT u.id,u.name,u.email,u.active,m.role FROM users u
                       LEFT JOIN memberships m ON m.user=u.id AND m.project=?
                       WHERE u.site_admin=0 AND (u.active=1 OR m.user IS NOT NULL)
                       ORDER BY u.name,u.email''', (project,))
    members = [
        {'Name': account['name'], 'Email': account['email'],
         'Role': PROJECT_ROLES[account['role']], 'Active': bool(account['active'])}
        for account in accounts if account['role']
    ]
    if members:
        st.dataframe(members, hide_index=True, width='stretch')
    else:
        st.caption('No project members assigned.')
    st.caption('Super-admins have access to every project through their workspace role.')
    if not accounts:
        return

    by_id = {account['id']: account for account in accounts}
    member = st.selectbox('User', list(by_id), index=None, placeholder='Choose an account', key='project-member:' + project,
                          format_func=lambda id: by_id[id]['name'] + ' · ' + by_id[id]['email'])
    if member is None:
        return
    account = by_id[member]
    current = account['role']
    st.caption('Current access · ' + PROJECT_ROLES.get(current, 'No project access') +
               (' · Account disabled' if not account['active'] else ''))

    if account['active']:
        roles = list(PROJECT_ROLES)
        role = st.selectbox('Access', roles, index=roles.index(current) if current else 0,
                            format_func=PROJECT_ROLES.__getitem__,
                            key=f'project-role:{project}:{member}:{current}')
        if st.button('Save access', type='primary', disabled=role == current):
            try:
                set_project_access(token, project, member, role)
                st.session_state.project_access_notice = (project, f'Project access saved for {account["name"]}.')
                st.rerun()
            except (ValueError, PermissionError) as error:
                st.error(str(error))
    if current and st.button('Remove project access', icon=':material/person_remove:'):
        try:
            removed = set_project_access(token, project, member, None)
            message = (f'Project access removed for {account["name"]}.' if removed
                       else f'{account["name"]} already has no access to this project.')
            st.session_state.project_access_notice = (project, message)
            st.rerun()
        except (ValueError, PermissionError) as error:
            st.error(str(error))
