"""XDG portal and KDE context. No direct compositor screen-grab fallback."""
import os,time,json,threading,uuid,queue,hashlib
from pathlib import Path
import dbus,dbus.service,dbus.mainloop.glib,gi
gi.require_version('Gst','1.0')
from gi.repository import GLib,Gst
from PIL import Image
from .privacy import eligible,inspect,matches
from .search import models_ready,embed
from .intelligence import caption

PORTAL='org.freedesktop.portal.Desktop'
ROOT='/org/freedesktop/portal/desktop'
CAST='org.freedesktop.portal.ScreenCast'
IFACE='org.recall3.Context'
def token():return 'r'+uuid.uuid4().hex
def locked():
    try:
        bus=dbus.SessionBus(private=True)
        try:return bool(bus.call_blocking('org.freedesktop.ScreenSaver','/ScreenSaver','org.freedesktop.ScreenSaver','GetActive','',(),timeout=2))
        finally:bus.close()
    except Exception:return True
class Context(dbus.service.Object):
    def __init__(self,cap):
        self.cap=cap
        self.name=dbus.service.BusName(IFACE,bus=cap.bus,do_not_queue=True)
        super().__init__(self.name,'/Context')
    @dbus.service.method(IFACE,in_signature='s',out_signature='b',async_callbacks=('reply','error'),sender_keyword='sender')
    def Report(self,data,reply,error,sender=None):
        if sender!=self.cap.kwin_owner:return reply(False)
        ctx=json.loads(data)
        if self.cap.alive:
            ctx['ts']=time.time();self.cap.context=ctx
        GLib.timeout_add(350,lambda:reply(self.cap.alive))
def pixels(sample):
    st=sample.get_caps().get_structure(0)
    w,h=st.get_value('width'),st.get_value('height')
    buf=sample.get_buffer();raw=buf.extract_dup(0,buf.get_size())
    return Image.frombytes('RGB',(w,h),raw,'raw','RGB',len(raw)//h,1)

class Capture:
    def __init__(self,db,notify,once=False,qrkey=None):
        self.db=db;self.cfg=db.settings;self.notify=notify;self.once=once;self.qrkey=qrkey
        self.alive=True;self.context={};self.pipes=[];self.session=None;self.loop=None;self.bus=None
        self.queue=queue.Queue(maxsize=4);self.pending=set();self.cache={};self.lastcloud=0;self.lastcheck=0;self.last_event=None
        self.state='Requesting permission';self.guard=threading.RLock();self.browsers={};self.lastactivity=time.time()
        self.lastctx='';self.valid_since=0
    def report(self,msg):
        if msg!=self.state:
            self.state=msg;self.notify('state',msg)
    def stop(self):
        with self.guard:self.alive=False;self.qrkey=None
        if self.loop:self.loop.quit()
    def fail(self,msg):
        self.report(msg);self.stop()
    def start(self):
        threading.Thread(target=self.run,daemon=True).start()
    def run(self):
        try:
            Gst.init(None)
            self.loop=GLib.MainLoop()
            self.bus=dbus.SessionBus(private=True,mainloop=dbus.mainloop.glib.DBusGMainLoop())
            self.kwin_owner=self.bus.get_name_owner('org.kde.KWin')
            self.receiver=Context(self)
            scripting=dbus.Interface(self.bus.get_object('org.kde.KWin','/Scripting'),'org.kde.kwin.Scripting')
            self.script='recall3-context'
            if scripting.isScriptLoaded(self.script):scripting.unloadScript(self.script)
            idx=scripting.loadScript(str(Path(__file__).with_name('context.js')),self.script,signature='ss')
            if idx<0:raise RuntimeError('KWin script failed')
            self.bus.get_object('org.kde.KWin',f'/Scripting/Script{idx}').run(dbus_interface='org.kde.kwin.Script')
            if self.cfg['screens'] or self.once:self.portal=dbus.Interface(self.bus.get_object(PORTAL,ROOT),CAST)
            if self.cfg['screens'] or self.once:
                self.request('CreateSession',[],dict(session_handle_token=token()),self.select)
            else:self.report('Activity only')
            threading.Thread(target=self.work,daemon=True).start()
            self.timer=GLib.timeout_add(400,self.tick)
            if self.alive:self.loop.run()
        except Exception as e:self.report('Capture unavailable · '+type(e).__name__+' '+str(e)[:160])
        finally:
            self.alive=False
            for p in self.pipes:p.set_state(Gst.State.NULL)
            try:
                if self.session:self.bus.get_object(PORTAL,self.session).Close(dbus_interface='org.freedesktop.portal.Session')
            except Exception:pass
            try:scripting.unloadScript(self.script)
            except Exception:pass
            if self.bus:self.bus.close()
            self.notify('stopped',self.state)
    def request(self,method,args,opts,callback):
        t=token();opts['handle_token']=t
        path=ROOT+'/request/'+self.bus.get_unique_name()[1:].replace('.','_')+'/'+t
        def done(code,data):
            match.remove()
            if not self.alive:return
            if code:return self.fail('Permission cancelled')
            try:callback(data)
            except Exception as e:self.fail("Portal failed · "+str(e)[:140])
        match=self.bus.add_signal_receiver(done,'Response','org.freedesktop.portal.Request',bus_name=PORTAL,path=path)
        getattr(self.portal,method)(*args,dbus.Dictionary(opts,signature='sv'))
    def select(self,data):
        self.session=data['session_handle']
        self.bus.add_signal_receiver(lambda *args:self.fail('Permission revoked'),'Closed','org.freedesktop.portal.Session',bus_name=PORTAL,path=self.session)
        opts=dict(types=dbus.UInt32(2 if self.cfg['level']==0 else 3),multiple=dbus.Boolean(not self.once),cursor_mode=dbus.UInt32(1))
        if self.cfg['restore'] and not self.once:
            opts['persist_mode']=dbus.UInt32(2)
            if saved:=self.db.get('restore'):opts['restore_token']=saved
        self.request('SelectSources',[self.session],opts,lambda _:self.request('Start',[self.session,''],{},self.open))
    def open(self,data):
        if not self.once and self.cfg['restore']:self.db.put('restore',str(data.get('restore_token','')))
        for n,(node,props) in enumerate(data['streams']):
            fd=self.portal.OpenPipeWireRemote(self.session,dbus.Dictionary({},signature='sv')).take()
            pipe=Gst.parse_launch(f'pipewiresrc fd={fd} path={int(node)} always-copy=true do-timestamp=true ! video/x-raw,max-framerate=2/1 ! queue leaky=downstream max-size-buffers=1 ! videoconvert ! video/x-raw,format=RGB ! appsink name=out emit-signals=true max-buffers=1 drop=true sync=false')
            pipe.get_by_name('out').connect('new-sample',self.receive,str(n+1))
            self.pipes.append(pipe)
            pipe.set_state(Gst.State.PLAYING)
        self.report('Waiting for eligible screen')
    def meta(self):
        return eligible(self.context,self.cfg,[i for rows in list(self.browsers.values()) for i in rows])
    def tick(self):
        if not self.alive:return False
        if locked():self.fail('Locked');return False
        for p in self.pipes:
            msg=p.get_bus().pop_filtered(Gst.MessageType.ERROR|Gst.MessageType.EOS)
            if msg:self.fail('Stream ended' if msg.type==Gst.MessageType.EOS else str(msg.parse_error()[0])[:160]);return False
        try:
            meta=self.meta();finger=json.dumps(self.context['windows'])
            if finger!=self.lastctx:
                self.lastctx=finger;self.valid_since=time.time();self.lastactivity=time.time()
                self.stamps={}
            if self.cfg['events'] and not self.once and meta!=self.last_event and time.time()-self.valid_since>.5:
                self.last_event=meta
                if not self.cfg['screens'] or matches(meta['app'],self.cfg['eventsOnly']):
                    self.queue.put_nowait(('Activity',dict(meta,action='Focused window',ts=time.time()),None))
            if self.pipes and time.time()-self.lastactivity>self.cfg['idle']:self.report('Idle')
        except ValueError as e:self.valid_since=0;self.lastctx='';self.report(str(e))
        except queue.Full:pass
        return True
    def receive(self,sink,mon):
        sample=sink.emit('pull-sample')
        if not sample or not self.alive:return Gst.FlowReturn.OK
        now=time.time()
        if not self.valid_since or now-self.valid_since<.55 or mon in self.pending:return Gst.FlowReturn.OK
        if now-self.stamps.get(mon,0)<self.cfg['interval']:return Gst.FlowReturn.OK
        try:
            meta=self.meta()
            if any(matches(w['app'],self.cfg['eventsOnly']) for w in self.context['windows']):return Gst.FlowReturn.OK
            if self.lastctx!=json.dumps(self.context['windows']):return Gst.FlowReturn.OK
            self.stamps[mon]=now
            if not self.cfg['events']:meta={'app':'Screen'}
            self.pending.add(mon)
            self.queue.put_nowait((mon,dict(meta,ts=now),pixels(sample)))
        except (ValueError,queue.Full):self.pending.discard(mon)
        except Exception:self.fail('Stream conversion failed')
        return Gst.FlowReturn.OK
    def work(self):
        while self.alive:
            try:mon,meta,im=self.queue.get(timeout=.5)
            except queue.Empty:continue
            try:
                if locked():self.fail('Locked');break
                meta['monitor']=mon
                fp=hashlib.blake2b(im.tobytes(),digest_size=16).digest() if im else None
                if im and self.cache.get(mon,(None,))[0]==fp and not self.once:
                    _,id,last,app=self.cache[mon]
                    if app==meta.get('title') and time.time()-last<max(45,self.cfg['interval']*2):
                        if time.time()-self.lastactivity<self.cfg['idle']:
                            with self.guard,self.db.lock,self.db.db:
                                if self.alive:self.db.db.execute("update moments set end=? where id=?",(meta['ts'],id))
                            self.cache[mon]=(fp,id,time.time(),app)
                        continue
                self.lastactivity=time.time();boxes=[];protected=None
                if im:
                    im,values,boxes,protected=inspect(im,self.cfg);meta.update(values)
                    if not matches(meta['app'],self.cfg['qrTrust']):protected=None
                with self.guard:
                    if not self.alive or locked():break
                    if self.once:
                        self.notify('now',(im,meta,boxes));self.stop();break
                    if time.time()-self.lastcheck>60:self.db.prune();self.lastcheck=time.time()
                    id,new=self.db.add(meta,im,boxes,protected,self.qrkey)
                    self.cache[mon]=(fp,id,time.time(),meta.get('title'))
                self.report('Recording' if im else 'Activity only')
                if new:self.notify('indexed',id)
            except ValueError as e:self.report(str(e))
            except Exception as e:self.fail('Indexing stopped · '+type(e).__name__)
            finally:self.pending.discard(mon)

