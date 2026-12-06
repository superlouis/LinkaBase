"""Topic-scoped navigation, default embedded drawing, and scope reset checks."""
import _bootstrap
import os,tempfile
from datetime import date
from unittest.mock import patch
os.environ['WORKSPACE_DIR']=tempfile.mkdtemp()
from store import init,save_doc,digest,new_diagram,execute,rows
from auth import init_auth,create_user,login
from collections_ui import timeline_markup,topic_colors
from notes import init_notes,create_note,add_child,list_notes,save_task
from projects import create_project
from streamlit.testing.v1 import AppTest
init();init_auth()
execute("CREATE TABLE notes(id TEXT PRIMARY KEY,project TEXT NOT NULL,title TEXT NOT NULL,summary TEXT DEFAULT '',created TEXT,updated TEXT)")
execute("INSERT INTO notes VALUES ('legacy','FIRST','Topic A','','2026-01-01','2026-01-01')")
init_notes();init_notes()
assert rows("SELECT start_date,target_date,status FROM notes WHERE id='legacy'")==[{'start_date':None,'target_date':None,'status':'Backlog'}]
owner=create_user('Owner','owner@example.com','password-12345',bootstrap=True)
token=login('owner@example.com','password-12345')
create_project(token,'First','FIRST');create_project(token,'Second','SECOND')
a='legacy';b=create_note(token,'FIRST','Topic B')
for topic,name in [(a,'Alpha'),(b,'Beta')]:
 save_doc('FIRST/'+name+'.md','# '+name,digest(''))
 add_child(token,'FIRST',topic,'doc','FIRST/'+name+'.md',name+' wiki')
drawing=new_diagram('FIRST','Alpha drawing')
child=add_child(token,'FIRST',a,'diagram',drawing,'Alpha drawing')
ui=AppTest.from_file(str(_bootstrap.PROJECT/'src/app.py'),default_timeout=30)
ui.session_state.token=token;ui.run();assert not ui.exception
next(s for s in ui.sidebar.selectbox if s.label=='Library topic').set_value(a).run()
with patch('surface.render_surface',return_value=None) as surface:
 next(x for x in ui.sidebar.button if x.label=='Wiki').click().run()
 assert not ui.exception
 markup=surface.call_args.args[0]
 assert 'Alpha wiki' in markup and 'Beta wiki' not in markup
 assert not any(s.label=='Parent topic' for s in ui.selectbox)
next(x for x in ui.sidebar.button if x.label=='Diagrams').click().run()
with patch('surface.render_surface',side_effect=[{'kind':'open','id':child},None]):ui.run()
assert not ui.exception
assert len(ui.get('iframe'))==1
assert '/editor/'+drawing in ui.get('iframe')[0].proto.src
assert not any(c.label=='Edit here' for c in ui.checkbox)
mode=next(g for g in ui.get('button_group') if g.label=='Diagram view')
assert mode.value=='Editor'
mode.set_value('Preview').run();assert not ui.exception
assert not ui.get('iframe')
assert any('No saved preview yet' in item.value for item in ui.info)
next(g for g in ui.get('button_group') if g.label=='Diagram view').set_value('Editor').run()
assert not ui.exception and ui.get('iframe')
# Changing topic clears the full reader; no cross-topic drawing is kept open.
with patch('surface.render_surface',return_value=None) as surface:
 next(s for s in ui.sidebar.selectbox if s.label=='Library topic').set_value(b).run()
 assert not ui.exception and not ui.get('iframe')
 assert 'Alpha drawing' not in surface.call_args.args[0]
 assert 'library_full' not in ui.session_state
# Returning to all topics restores the complete library.
with patch('surface.render_surface',return_value=None) as surface:
 next(x for x in ui.sidebar.button if x.label=='Wiki').click().run()
 next(s for s in ui.sidebar.selectbox if s.label=='Library topic').set_value('').run()
 assert 'Alpha wiki' in surface.call_args.args[0] and 'Beta wiki' in surface.call_args.args[0]
# Topic selection never leaks across projects.
next(s for s in ui.sidebar.selectbox if s.label=='Project').set_value('SECOND').run()
assert not ui.exception
assert next(s for s in ui.sidebar.selectbox if s.label=='Library topic').value==''
reader=create_user('Reader','reader@example.com','password-12345')
execute('INSERT INTO memberships VALUES (?,?,?)',(reader,'FIRST','read'))
reader_token=login('reader@example.com','password-12345')
read_ui=AppTest.from_file(str(_bootstrap.PROJECT/'src/app.py'),default_timeout=30)
read_ui.session_state.token=reader_token;read_ui.session_state.page='Diagrams'
read_ui.run();assert not read_ui.exception
with patch('surface.render_surface',side_effect=[{'kind':'open','id':child},None]):read_ui.run()
assert not read_ui.exception and read_ui.get('iframe')
assert any('Read-only drawing' in c.value for c in read_ui.caption)
read_ui.session_state.page='Topics';read_ui.session_state.selected_note=a;read_ui.session_state.selected_child=child
read_ui.run();assert not read_ui.exception
assert next(b for b in read_ui.sidebar.button if b.label=='Diagrams').proto.type=='primary'
assert next(b for b in read_ui.sidebar.button if b.label=='Topics').proto.type=='secondary'

schedule_ui=AppTest.from_file(str(_bootstrap.PROJECT/'src/app.py'),default_timeout=30)
schedule_ui.session_state.token=token
schedule_ui.session_state.page='Topics'
schedule_ui.run()
next(button for button in schedule_ui.button if button.label=='New topic').click().run()
assert not schedule_ui.exception
next(field for field in schedule_ui.text_input if field.label=='Topic title').set_value('Planned release')
next(field for field in schedule_ui.selectbox if field.label=='Topic status').set_value('Ready')
target=next(field for field in schedule_ui.date_input if field.label=='Target completion date (optional)')
start=next(field for field in schedule_ui.date_input if field.label=='Start date (optional)')
assert start.value is None and target.value is None
start.set_value(date(2030, 5, 15))
target.set_value(date(2030, 6, 15))
next(button for button in schedule_ui.button if button.label=='Save topic').click().run()
assert not schedule_ui.exception
planned=next(note for note in list_notes(token,'FIRST') if note['title']=='Planned release')
assert planned['start_date']=='2030-05-15' and planned['target_date']=='2030-06-15' and planned['status']=='Ready'
colors=topic_colors(list_notes(token,'FIRST'))
assert len(set(colors.values()))==len(colors)
assert len(set(topic_colors([{'id':str(i)} for i in range(30)]).values()))==30
with patch('surface.render_surface',return_value=None) as surface:
 next(button for button in schedule_ui.button if button.label=='All topics').click().run()
 markup=surface.call_args.args[0]
 chart,cards=markup.split('<div class="topic-grid">',1)
 assert 'Topic timeline' in chart and 'May 2030' in chart and 'June 2030' in chart
 assert 'Planned release' in chart and '2030-06-15' in chart and '31 days' in chart
 assert 'gantt-bar' in chart and 'gantt-gridline' in chart
 assert f'--bar-color:{colors[planned["id"]]}' in chart
 assert 'data-start-day=' in chart and 'class="gantt-today-key" hidden' in chart
 assert 'Topic A' not in chart and 'Topic A' in cards and 'Start 2030-05-15' in cards
long_chart=timeline_markup([dict(planned,start_date=None,created='2026-01-01')])
assert 'Jan 2026' in long_chart and '2030' in long_chart
same_day=timeline_markup([dict(planned,start_date=planned['target_date'])])
assert '0 days' in same_day and 'gantt-target' in same_day and 'gantt-bar' not in same_day
start_only=timeline_markup([dict(planned,target_date=None)])
assert '2030-05-15' in start_only and 'gantt-start' in start_only and 'gantt-bar' not in start_only
save_task(token,'FIRST','TASK',dict(title='Publish release',status='Ready',priority='Medium',
                                  owner='',due='',description=''),'note:'+planned['id'])
with patch('surface.render_surface',side_effect=[{'kind':'topic','id':planned['id']},None]) as surface:
 schedule_ui.run()
 detail,key,_=surface.call_args.args
 assert key=='topic-duration:FIRST:'+planned['id']
 assert 'Topic duration' in detail and 'Planned release' in detail and '31 days' in detail
 assert f'--bar-color:{colors[planned["id"]]}' in detail
 assert 'Topic A' not in detail and 'data-action' not in detail
assert any('Ready · Start 2030-05-15 · Target 2030-06-15' in caption.value for caption in schedule_ui.caption)
assert any(button.label=='Publish release · Ready' for button in schedule_ui.button)
next(button for button in schedule_ui.button if button.label=='Edit topic').click().run()
target=next(field for field in schedule_ui.date_input if field.label=='Target completion date (optional)')
assert target.value==date(2030, 6, 15)
start=next(field for field in schedule_ui.date_input if field.label=='Start date (optional)')
assert start.value==date(2030, 5, 15)
start.set_value(date(2030, 7, 1))
next(button for button in schedule_ui.button if button.label=='Save topic').click().run()
assert any('on or after the start date' in error.value for error in schedule_ui.error)
next(field for field in schedule_ui.checkbox if field.label=='Remove start date').check()
next(field for field in schedule_ui.checkbox if field.label=='Remove target completion date').check()
next(field for field in schedule_ui.selectbox if field.label=='Topic status').set_value('Done')
with patch('surface.render_surface',return_value=None) as surface:
 next(button for button in schedule_ui.button if button.label=='Save topic').click().run()
 assert 'No start or target completion date set.' in surface.call_args.args[0]
assert not schedule_ui.exception
updated=next(note for note in list_notes(token,'FIRST') if note['id']==planned['id'])
assert updated['start_date'] is None and updated['target_date'] is None and updated['status']=='Done'
print('PASS: topic scope, embedded editor/preview, project isolation, and Gantt scheduling')
