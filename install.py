#!/usr/bin/python3
import os, subprocess, sys, time, shutil
from pathlib import Path
from gi.repository import Gio, GLib
root = Path(__file__).resolve().parent
prefix = Path(GLib.get_user_data_dir())/'scroll-pinyin'
components = prefix/'component'
binary = prefix/'scroll-pinyin'
xml = components/'scroll-pinyin.xml'
conf = Path(GLib.get_user_config_dir())/'environment.d/80-scroll-pinyin.conf'
settings = Gio.Settings.new('org.gnome.desktop.input-sources')
source = ('ibus','scroll-pinyin')
def update(add):
    sources = settings.get_value('sources').unpack()
    if add and source not in sources: sources.append(source)
    if not add and source in sources: sources.remove(source)
    settings.set_value('sources',GLib.Variant('a(ss)',sources))
    Gio.Settings.sync()
def run(*args): subprocess.run(args,check=True,timeout=15)
remove = '--remove' in sys.argv
paths = os.getenv('IBUS_COMPONENT_PATH','/usr/share/ibus/component').split(':')
paths = [p for p in paths if p and p!=str(components)]
if remove:
    update(False)
    conf.unlink(missing_ok=True)
    xml.unlink(missing_ok=True)
    binary.unlink(missing_ok=True)
else:
    assert (Path(GLib.get_user_config_dir())/'ibus/rime/build/rime_ice.schema.yaml').exists()
    components.mkdir(parents=True,exist_ok=True)
    conf.parent.mkdir(parents=True,exist_ok=True)
    tmp=prefix/'scroll-pinyin.new'
    shutil.copyfile(root/'scroll-pinyin',tmp)
    tmp.chmod(0o755)
    tmp.replace(binary)
    xml.write_text((root/'component.xml').read_text().replace('@BIN@',str(binary)))
    paths.append(str(components))
    conf.write_text('IBUS_COMPONENT_PATH='+':'.join(paths)+'\n')
os.environ['IBUS_COMPONENT_PATH']=':'.join(paths)
run('ibus','write-cache')
run('ibus-daemon','--panel','disable','--daemonize','--replace')
for _ in range(20):
    time.sleep(.5)
    engines=subprocess.run(['ibus','list-engine'],capture_output=True,text=True,timeout=5).stdout
    if 'rime -' in engines and ('scroll-pinyin -' in engines) != remove: break
else: raise RuntimeError('IBus did not load the expected engines')
if not remove:
    update(True)
    time.sleep(1)
    subprocess.run(['ibus','engine','scroll-pinyin'],timeout=15)
time.sleep(.5)
active=subprocess.check_output(['ibus','engine'],text=True).strip()
print(active)
if not remove and active != 'scroll-pinyin': raise RuntimeError('请在输入源中选择卷轴拼音')
print(settings.get_value('sources').unpack())
