import _bootstrap
import os,tempfile
os.environ['WORKSPACE_DIR']=tempfile.mkdtemp()
from store import init,execute,rows
from auth import *
from notes import init_notes
from projects import create_project,rename_project
from streamlit.testing.v1 import AppTest
init();init_auth();init_notes()
a=create_user('Super','super@example.com','password-12345',bootstrap=True);at=login('super@example.com','password-12345')
b=create_user('Admin','admin@example.com','password-12345');bt=login('admin@example.com','password-12345')
create_project(at,'One','ONE');create_project(at,'Two','TWO');execute('INSERT INTO memberships VALUES (?,?,?)',(b,'ONE','admin'))
rename_project(bt,'ONE','Renamed')
for f in [lambda:create_project(bt,'Denied','NOPE'),lambda:rename_project(bt,'TWO','Denied'),lambda:set_super_admin(bt,b,True),lambda:set_super_admin(at,a,False)]:
 try:f();raise AssertionError('Unauthorized or last-admin mutation succeeded')
 except (PermissionError,ValueError):pass

member=create_user('Member','member@example.com','password-12345')
member_token=login('member@example.com','password-12345')
set_project_access(bt,'ONE',member,'write')
set_project_access(at,'TWO',member,'read')
app_file=str(_bootstrap.PROJECT/'src'/'app.py')
member_ui=AppTest.from_file(app_file)
member_ui.session_state.token=member_token
member_ui.run()
assert member_ui.sidebar.selectbox[0].value=='ONE'
admin_ui=AppTest.from_file(app_file)
admin_ui.session_state.token=bt
admin_ui.session_state.page='Administration'
admin_ui.run()
assert not admin_ui.exception
next(field for field in admin_ui.selectbox if field.label=='User').set_value(member).run()
assert next(field for field in admin_ui.selectbox if field.label=='Access').value=='write'
next(button for button in admin_ui.button if button.label=='Remove project access').click().run()
assert not admin_ui.exception and any('Project access removed' in message.value for message in admin_ui.success)
assert not rows('SELECT 1 FROM memberships WHERE user=? AND project=?',(member,'ONE'))
try:require(member_token,'ONE');raise AssertionError('Removed member still has project access')
except PermissionError:pass
assert require(member_token,'TWO')['id']==member
member_ui.run()
assert not member_ui.exception and member_ui.sidebar.selectbox[0].value=='TWO'
assert member_ui.sidebar.selectbox[0].options==['Two']
assert not any(button.label=='Remove project access' for button in admin_ui.button)
set_project_access(at,'ONE',member,'read')
try:set_account_active(bt,member,False);raise AssertionError('Project admin disabled an account')
except PermissionError:pass
set_account_active(at,member,False)
assert user_for(member_token) is None
admin_ui.run()
assert not admin_ui.exception
assert any('Account disabled' in caption.value for caption in admin_ui.caption)
next(button for button in admin_ui.button if button.label=='Remove project access').click().run()
assert not rows('SELECT 1 FROM memberships WHERE user=? AND project=?',(member,'ONE'))
set_account_active(at,member,True)
assert user_for(member_token) is None
assert require(login('member@example.com','password-12345'),'TWO')['id']==member
set_super_admin(at,b,True);assert user_for(bt)['site_admin'];create_project(bt,'Three','THREE')
set_super_admin(bt,a,False);assert not user_for(at)['site_admin'];assert role_for(user_for(bt),'TWO')=='admin'
print('PASS: project scope, membership removal, session revocation and super-admin roles')
