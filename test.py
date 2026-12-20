import shutil, os, tempfile, subprocess, time, pathlib, gi
from pathlib import Path
gi.require_version('IBus','1.0')
from gi.repository import IBus, GLib, Gio
root = Path(__file__).resolve().parent
sandbox=tempfile.TemporaryDirectory()
tmp=Path(sandbox.name)
(tmp/'ibus').mkdir()
(tmp/'ibus/rime').symlink_to(Path.home()/'.config/ibus/rime')
shutil.copy(root/'scroll-pinyin',tmp/'engine')
(tmp/'engine').chmod(0o700)
(tmp/'component.xml').write_text((root/'component.xml').read_text().replace('@BIN@',str(tmp/'engine')))
os.environ.update(XDG_CONFIG_HOME=str(tmp), XDG_DATA_HOME=str(tmp), XDG_CACHE_HOME=str(tmp),IBUS_COMPONENT_PATH=str(tmp)+':/usr/share/ibus/component',IBUS_ADDRESS='unix:path='+str(tmp/'sock'),GSETTINGS_BACKEND='memory')
IBus.init()
daemon=subprocess.Popen(['ibus-daemon','-s','-E','disable','-a',os.environ['IBUS_ADDRESS']])
try:
 time.sleep(.35)
 bus=IBus.Bus.new()
 assert bus.is_connected()
 assert any(e.get_name()=='scroll-pinyin' for e in bus.list_engines())
 panel=IBus.PanelService.new(bus.get_connection())
 assert bus.request_name('org.freedesktop.IBus.Panel',0)==1
 ic=bus.create_input_context('scroll-test')
 ic.set_capabilities(IBus.Capabilite.FOCUS|IBus.Capabilite.PREEDIT_TEXT)
 tables=[]; commits=[]; orientations=[]
 panel.connect('update-lookup-table',lambda _,t,v: orientations.append(t.get_orientation()) if v else None)
 panel.connect('update-lookup-table',lambda _,t,v: tables.append([t.get_candidate(i).get_text() for i in range(t.get_number_of_candidates())]) if v else None)
 ic.connect('commit-text',lambda _,t: commits.append(t.get_text()))
 def pump(ms=30):
  loop=GLib.MainLoop();GLib.timeout_add(ms,lambda:loop.quit());loop.run()
 previews=[];aux=[]
 ic.connect('update-preedit-text',lambda _,t,c,v:previews.append(t.get_text()) if v else None)
 panel.connect('update-auxiliary-text',lambda _,t,v:aux.append(t.get_text()) if v else None)
 ic.focus_in();pump()
 assert bus.set_global_engine('scroll-pinyin'); pump()
 def send(c):
  ic.process_key_event(ord(c),0,0);ic.process_key_event(ord(c),0,IBus.ModifierType.RELEASE_MASK);pump()
 for c in 'shi':send(c)
 def press(k):send(chr(k))
 def grid():
  return [row.replace('【','').replace('】','').replace('　','') for row in tables[-1]]
 def marked():
  return next(row.split('【')[1].split('】')[0] for row in tables[-1] if '【' in row)
 first=tables[-1];assert len(first)==6 and orientations[-1]==IBus.Orientation.HORIZONTAL
 press(IBus.KEY_Right);assert tables[-1]==first
 press(IBus.KEY_Up);assert marked()==first[0]
 press(IBus.KEY_Escape);assert tables[-1]==first
 press(IBus.KEY_Down);original=grid();print(original)
 assert len(original)==4 and orientations[-1]==IBus.Orientation.VERTICAL
 assert all(row[::2]=='123456' for row in original)
 assert original[0][1::2]==''.join(first)
 for i in range(5):press(IBus.KEY_Right)
 assert marked()==first[5]
 for i in range(3):press(IBus.KEY_Down)
 assert '6【' in tables[-1][3]
 press(IBus.KEY_Down);assert grid()[:3]==original[1:] and '6【' in tables[-1][3]
 press(IBus.KEY_Up);press(IBus.KEY_Left);assert '5【' in tables[-1][2]
 assert not ic.process_key_event(IBus.KEY_Tab,0,0)
 expected=marked();send(' ');assert commits[-1]==expected
 for c in 'ma':send(c)
 press(IBus.KEY_Down);press(IBus.KEY_Down);expected=grid()[1][-1];send('6');assert commits[-1]==expected
 for c in 'nihao':send(c)
 send(' ');assert commits[-1]=='你好'
 print('grid',commits)
 assert len(commits)==3,commits
 commits.clear()
 for c in 'nihao ,nihao ,,,':send(c)
 print('sequence',commits,flush=True)
 assert commits==['你好','，','你好','，','，','，'],commits
 commits.clear()
 for _ in range(15):
  for c in 'nihao ,':
   ic.process_key_event(ord(c),0,0)
   ic.process_key_event(ord(c),0,IBus.ModifierType.RELEASE_MASK)
 pump();pump()
 print('rapid',len(commits),commits[:6],flush=True)
 assert commits==['你好','，']*15,commits

 commits.clear()
 def tap_shift(k):
  ic.process_key_event(k,0,0)
  ic.process_key_event(k,0,IBus.ModifierType.SHIFT_MASK|IBus.ModifierType.RELEASE_MASK)
  pump()
 for to_en,to_zh in [(IBus.KEY_Shift_L,IBus.KEY_Shift_R),(IBus.KEY_Shift_R,IBus.KEY_Shift_L)]:
  commits.clear()
  tap_shift(to_en)
  assert aux[-1]=='英文'
  ic.process_key_event(to_en,0,0)
  assert not ic.process_key_event(ord('A'),0,IBus.ModifierType.SHIFT_MASK)
  ic.process_key_event(ord('A'),0,IBus.ModifierType.SHIFT_MASK|IBus.ModifierType.RELEASE_MASK)
  ic.process_key_event(to_en,0,IBus.ModifierType.RELEASE_MASK)
  for c in 'nihao, ':
   assert not ic.process_key_event(ord(c),0,0)
   ic.process_key_event(ord(c),0,IBus.ModifierType.RELEASE_MASK)
  pump();assert not commits
  tap_shift(to_zh)
  assert aux[-1]=='中文'
  for c in 'nihao':send(c)
  press(IBus.KEY_Down);assert marked()=='你好'
  send(' ');assert commits==['你好']
 print('Shift toggle OK',flush=True)
 commits.clear()
 def punctuation_key(k=IBus.KEY_F13,code=0,mods=0,handled=True):
  for state in (mods,mods|IBus.ModifierType.RELEASE_MASK):
   assert ic.process_key_event(k,code,state)==handled,(k,code,state)
  pump()
 def check_punctuation(expected):
  commits.clear()
  output=''
  for c in ',.!?':
   mods=IBus.ModifierType.SHIFT_MASK if c in '!?' else 0
   handled=ic.process_key_event(ord(c),0,mods)
   ic.process_key_event(ord(c),0,mods|IBus.ModifierType.RELEASE_MASK)
   pump()
   output+=''.join(commits)+('' if handled else c)
   commits.clear()
  assert output==expected,output
 punctuation_key(mods=IBus.ModifierType.CONTROL_MASK,handled=False)
 punctuation_key(mods=IBus.ModifierType.SHIFT_MASK,handled=False)
 check_punctuation('，。！？')
 punctuation_key()
 assert aux[-1]=='英文标点'
 check_punctuation(',.!?')
 tap_shift(IBus.KEY_Shift_L)
 punctuation_key(handled=False)
 tap_shift(IBus.KEY_Shift_R)
 check_punctuation(',.!?')
 for c in 'nihao':send(c)
 for _ in range(3):press(IBus.KEY_Left)
 punctuation_key(IBus.KEY_Tools,183)
 assert aux[-1]=='ni│hao  中文标点',aux[-1]
 pump(800)
 assert aux[-1]=='ni│hao' and not commits
 send(' ');assert commits==['你好'],commits
 check_punctuation('，。！？')
 for c in 'shi':send(c)
 press(IBus.KEY_Down);press(IBus.KEY_Down);press(IBus.KEY_Right)
 selected=marked()
 punctuation_key(IBus.KEY_Tools,191)
 assert aux[-1].endswith('英文标点') and marked()==selected
 send(' ');assert commits==[selected],commits
 check_punctuation(',.!?')
 punctuation_key()
 assert aux[-1]=='中文标点'
 check_punctuation('，。！？')
 print('F13 punctuation OK',flush=True)
 lock=IBus.ModifierType.LOCK_MASK
 def caps_toggle(enabled):
  assert not ic.process_key_event(IBus.KEY_Caps_Lock,0,0 if enabled else lock)
  assert not ic.process_key_event(IBus.KEY_Caps_Lock,0,(lock if enabled else 0)|IBus.ModifierType.RELEASE_MASK)
  pump()
 def direct_key(k,mods=lock):
  assert not ic.process_key_event(k,0,mods)
  assert not ic.process_key_event(k,0,mods|IBus.ModifierType.RELEASE_MASK)
 for c in 'nihao':send(c)
 press(IBus.KEY_Down);press(IBus.KEY_Right)
 caps_toggle(True)
 for c in 'ABC,. ':direct_key(ord(c))
 direct_key(ord('a'),lock|IBus.ModifierType.SHIFT_MASK)
 direct_key(IBus.KEY_Shift_L)
 direct_key(IBus.KEY_F13)
 caps_toggle(False)
 assert commits==['nihao'],commits
 for c in 'nihao ,':send(c)
 assert commits==['nihao','你好','，'],commits
 punctuation_key()
 tap_shift(IBus.KEY_Shift_L)
 caps_toggle(True);direct_key(IBus.KEY_Shift_R);caps_toggle(False)
 direct_key(ord('a'),0)
 tap_shift(IBus.KEY_Shift_R)
 check_punctuation(',.!?')
 punctuation_key()
 # A window can gain focus while Caps Lock is already on.
 direct_key(ord('N'));direct_key(ord(','))
 for c in 'nihao ,':send(c)
 assert commits==['你好','，'],commits
 print('Caps Lock OK',flush=True)
 commits.clear()
 for c in 'nihao':send(c)
 press(IBus.KEY_BackSpace)
 print('BackSpace',aux[-1],flush=True)
 assert aux[-1].replace(' ','')=='niha│'
 press(IBus.KEY_Down)
 press(IBus.KEY_Delete)
 print('Delete',aux[-1],flush=True)
 assert aux[-1].replace(' ','')=='nih│'
 assert orientations[-1]==IBus.Orientation.HORIZONTAL
 for c in 'ao':send(c)
 tap_shift(IBus.KEY_Shift_L)
 assert commits==['nihao'],commits
 for c in 'nihao':send(c)
 press(IBus.KEY_Down);press(IBus.KEY_Right)
 tap_shift(IBus.KEY_Shift_R)
 assert commits==['nihao','nihao'],commits
 for c in 'nihao':send(c)
 ic.process_key_event(IBus.KEY_Shift_L,0,0)
 assert not ic.process_key_event(IBus.KEY_ISO_Left_Tab,0,IBus.ModifierType.SHIFT_MASK)
 ic.process_key_event(IBus.KEY_Shift_L,0,IBus.ModifierType.RELEASE_MASK)
 pump()
 send(' ')
 assert commits==['nihao','nihao','你好'],commits
 send('n');press(IBus.KEY_KP_Delete)
 assert not ic.process_key_event(IBus.KEY_BackSpace,0,0)
 assert not ic.process_key_event(IBus.KEY_Delete,0,0)
 print('editing',commits,flush=True)

 commits.clear()
 for c in 'niohao':send(c)
 for _ in range(3):press(IBus.KEY_Left)
 assert aux[-1]=='nio│hao',aux[-1]
 press(IBus.KEY_BackSpace)
 assert aux[-1]=='ni│hao' and tables[-1][0]=='你好',(aux[-1],tables[-1])
 press(IBus.KEY_Down);press(IBus.KEY_Right);press(IBus.KEY_Escape)
 assert aux[-1]=='ni│hao'
 send(' ')
 assert commits==['你好'],commits
 for c in 'niohao':send(c)
 for _ in range(4):press(IBus.KEY_Left)
 press(IBus.KEY_Delete)
 assert aux[-1]=='ni│hao',aux[-1]
 press(IBus.KEY_Right);assert aux[-1]=='nih│ao'
 press(IBus.KEY_BackSpace);assert aux[-1]=='ni│ao'
 send('h');assert aux[-1]=='nih│ao' and tables[-1][0]=='你好'
 tap_shift(IBus.KEY_Shift_L)
 assert commits==['你好','nihao'],commits
 for c in 'ihao':send(c)
 for _ in range(5):press(IBus.KEY_Left)
 press(IBus.KEY_BackSpace);assert aux[-1]=='│ihao'
 send('n');assert aux[-1]=='n│ihao',aux[-1]
 send(' ');assert commits==['你好','nihao','你好']
 assert not ic.process_key_event(IBus.KEY_Left,0,0)
 print('caret',commits,flush=True)

 commits.clear()
 for enter in (IBus.KEY_Return,IBus.KEY_KP_Enter):
  for expanded in (False,True):
   for c in 'nihao':send(c)
   if expanded:
    press(IBus.KEY_Down);press(IBus.KEY_Right)
   else:
    press(IBus.KEY_Left)
   assert ic.process_key_event(enter,0,0)
   ic.process_key_event(enter,0,IBus.ModifierType.RELEASE_MASK)
   pump()
   assert not ic.process_key_event(enter,0,0)
   ic.process_key_event(enter,0,IBus.ModifierType.RELEASE_MASK)
 assert commits==['nihao']*4,commits
 for c in 'nihao ':send(c)
 assert commits==['nihao']*4+['你好'],commits
 print('enter',commits,flush=True)

 ic.set_post_process_key_event(True);pump()
 commits.clear()
 for c in 'nihao ,nihao ,':
  for state in (0,IBus.ModifierType.RELEASE_MASK):
   ic.process_key_event(ord(c),0,state)
   ic.post_process_key_event()
 pump();print('sync',commits,flush=True)
 assert commits==['你好','，']*2
 assert not previews and aux, (previews,aux)
 ic.focus_out();pump()
 if os.environ.get('SCROLL_GTK_TEST'):
  os.environ.update(GTK_IM_MODULE='ibus',IBUS_ENABLE_SYNC_MODE='1',GDK_BACKEND='x11',GTK_A11Y='none')
  gi.require_version('Gtk','3.0');gi.require_version('Gdk','3.0')
  from gi.repository import Gtk,Gdk
  window=Gtk.OffscreenWindow();entry=Gtk.Entry();window.add(entry);window.show_all();pump()
  im=Gtk.IMMulticontext();im.set_context_id('ibus');im.set_client_window(entry.get_window());im.focus_in()
  im.connect('commit',lambda _,t:entry.set_text(entry.get_text()+t))
  for _ in range(10):pump()
  def gtk_key(k,mods=0):
   for release in (False,True):
    ev=Gdk.Event.new(Gdk.EventType.KEY_RELEASE if release else Gdk.EventType.KEY_PRESS)
    ev.window=entry.get_window();ev.keyval=k;ev.hardware_keycode=Gdk.Keymap.get_default().get_entries_for_keyval(k)[1][0].keycode
    ev.state=mods
    if k in (IBus.KEY_Shift_L,IBus.KEY_Shift_R):
     ev.is_modifier=True
     if release:ev.state=Gdk.ModifierType.SHIFT_MASK
    ev.set_device(Gdk.Display.get_default().get_default_seat().get_keyboard())
    im.filter_keypress(ev.key);pump()
  for c in 'nihao ,nihao ,,,':gtk_key(ord(c))
  for c in 'nihaoxx':gtk_key(ord(c))
  for k in (IBus.KEY_Delete,IBus.KEY_BackSpace,IBus.KEY_Shift_R):gtk_key(k)
  for c in 'niohao':gtk_key(ord(c))
  for _ in range(3):gtk_key(IBus.KEY_Left)
  gtk_key(IBus.KEY_BackSpace);gtk_key(IBus.KEY_space)
  for c in 'nihao':gtk_key(ord(c))
  gtk_key(IBus.KEY_Return)
  gtk_key(IBus.KEY_Shift_L)
  for c in 'abc,':gtk_key(ord(c))
  gtk_key(IBus.KEY_Shift_R)
  for c in 'nihao ':gtk_key(ord(c))
  print('GTK',entry.get_text(),flush=True)
  assert entry.get_text()=='你好，你好，，，nihao你好nihaoabc,你好'
  entry.set_text('')
  for c in 'ni':gtk_key(ord(c))
  gtk_key(IBus.KEY_Caps_Lock)
  for c in 'ABC,.':gtk_key(ord(c),Gdk.ModifierType.LOCK_MASK)
  gtk_key(IBus.KEY_Caps_Lock,Gdk.ModifierType.LOCK_MASK)
  for c in 'nihao ,':gtk_key(ord(c))
  print('GTK Caps Lock',entry.get_text(),flush=True)
  assert entry.get_text()=='niABC,.你好，'
  if Gdk.Keymap.get_for_display(window.get_display()).get_entries_for_keyval(IBus.KEY_F13)[0]:
   entry.set_text('')
   gtk_key(IBus.KEY_F13)
   for c in 'nihao ,.':gtk_key(ord(c))
   gtk_key(IBus.KEY_F13)
   for c in 'nihao ,.':gtk_key(ord(c))
   print('GTK F13',entry.get_text(),flush=True)
   assert entry.get_text()=='你好,.你好，。'
  im.focus_out();window.destroy()
finally:
 daemon.terminate();daemon.wait(timeout=3)
