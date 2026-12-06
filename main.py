import asyncio, threading, os, csv, json, re
from datetime import datetime, timezone
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.core.text import LabelBase
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.spinner import Spinner, SpinnerOption
from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.checkbox import CheckBox
from kivy.uix.progressbar import ProgressBar
from kivy.graphics import Color, RoundedRectangle, Line, Ellipse
from kivy.utils import get_color_from_hex

BG=get_color_from_hex('#10151F')
SURFACE=get_color_from_hex('#202B3B')
ACCENT=get_color_from_hex('#A8C7FA')
INK=get_color_from_hex('#10233E')
MUTED=get_color_from_hex('#B5C3D8')

def rounded(widget, color, radius=16):
    with widget.canvas.before:
        tint=Color(*color)
        shape=RoundedRectangle(pos=widget.pos,size=widget.size,radius=[dp(radius)])
    def sync(*args):
        shape.pos=widget.pos;shape.size=widget.size
    widget.bind(pos=sync,size=sync)
    return tint

class NavButton( Button ):
    def __init__(self, key, **kw):
        super().__init__(**kw)
        self.key=key;self.background_normal='';self.background_down='';self.background_color=(0,0,0,0)
        self.tint=rounded(self,SURFACE,18)
        self.bind(pos=self.draw_icon,size=self.draw_icon)
        self.select(False)
    def select(self,active):
        self.tint.rgba=ACCENT if active else SURFACE
        self.color=INK if active else MUTED
        self.draw_icon()
    def draw_icon(self,*args):
        self.canvas.after.clear()
        x=self.center_x;y=self.top-dp(16);u=dp(7)
        with self.canvas.after:
            Color(*self.color)
            if self.key=='login':
                Line(circle=(x,y,u),width=1.4);Line(points=[x,y-u,x,y-2*u,x+u,y-2*u],width=1.4)
            elif self.key=='scan':
                Line(rectangle=(x-u,y-u,2*u,2*u),width=1.4);Line(points=[x-u,y,x+u,y],width=1.4)
            elif self.key=='result':
                for i,h in enumerate((.7,1.4,2)):
                    Line(points=[x-u+i*u,y-u,x-u+i*u,y-u+h*u],width=2)
            else:
                Line(circle=(x,y,u),width=1.4);Line(points=[x,y+u*.6,x,y,x+u*.5,y-u*.3],width=1.4)

class ModernButton(Button):
    def __init__(self, tone='secondary', **kw):
        super().__init__(**kw)
        self.tone=tone;self.background_normal='';self.background_down='';self.background_color=(0,0,0,0)
        self.tint=rounded(self,SURFACE)
        self.bind(state=lambda *_:self.paint());self.paint()
    def paint(self):
        c=ACCENT if self.tone=='primary' else (get_color_from_hex('#452B37') if self.tone=='danger' else SURFACE)
        self.tint.rgba=tuple(x*.82 for x in c[:3])+(1,) if self.state=='down' else c
        self.color=INK if self.tone=='primary' else (1,1,1,1)
    def select(self,active):
        self.tone='primary' if active else 'secondary';self.paint()

class ModernSpinner(Spinner):
    def __init__(self, **kw):
        super().__init__(**kw);self.background_normal='';self.background_down='';self.background_color=(0,0,0,0);rounded(self,SURFACE)
        self.halign='center';self.valign='middle';self.padding=[dp(12),dp(8)];self.shorten=True;self.shorten_from='right';self.bind(size=lambda w,v:setattr(w,'text_size',(max(0,v[0]-dp(24)),v[1])))

class Option(SpinnerOption):
    def __init__(self, **kw):
        super().__init__(**kw); self.height=dp(56)

class Analyzer(App):
    def build(self):
        font='/system/fonts/Roboto-Regular.ttf'
        if os.path.isfile(font):LabelBase.register(name='Roboto',fn_regular=font)
        Window.clearcolor=BG
        Window.softinput_mode='below_target'
        self.loop=None; self.client=None; self.groups={}; self.topics={}; self.busy=False; self.need_password=False; self.cancel=False; self.fields={}; self.last=None
        self.manager=ScreenManager()
        root=BoxLayout(orientation='vertical',padding=[dp(16),dp(12),dp(16),dp(12)],spacing=dp(10))
        header=Label(text='[b]Telegram Analyzer[/b]  [color=b5c3d8] /  1.4.3[/color]',markup=True,font_size='21sp',size_hint_y=None,height=dp(48),halign='left',valign='middle');header.bind(size=lambda w,v:setattr(w,'text_size',v));root.add_widget(header)
        self.nav_buttons={}
        nav=BoxLayout(size_hint_y=None,height=dp(58),spacing=dp(6))
        for title,key in [('Kết nối','login'),('Quét','scan'),('Kết quả','result'),('Lịch sử','history')]:
            b=NavButton(key,text='\n'+title,font_size='12sp');b.bind(on_release=lambda _,k=key:self.go(k));b.select(key=='login');self.nav_buttons[key]=b;nav.add_widget(b)
        root.add_widget(self.manager)
        self.status=Label(text='Sẵn sàng',size_hint_y=None,height=dp(56),font_size='13sp',color=MUTED,halign='center',valign='middle')
        self.status.bind(size=lambda w,v:setattr(w,'text_size',v));root.add_widget(self.status);root.add_widget(nav)
        p=self.page('login')
        self.heading(p,'Kết nối Telegram')
        for key,hint,secret in [('id','API ID',False),('hash','API Hash',True),('phone','Số điện thoại +84',False),('code','Mã OTP',True),('password','Mật khẩu 2FA (nếu có)',True)]:
            self.field(p,key,hint,secret)
        p.add_widget(self.button('Gửi mã / Kết nối lại',lambda:self.submit_action(self.connect)))
        p.add_widget(self.button('Đăng nhập',lambda:self.submit_action(self.login)))
        p.add_widget(self.button('Đăng xuất',lambda:self.submit_action(self.logout)))
        p=self.page('scan');self.heading(p,'Phân tích');p=self.section(p,'01  Nhóm và chủ đề')
        p.add_widget(self.button('Tải danh sách nhóm',lambda:self.submit_action(self.load)))
        self.field(p,'search','Tìm nhóm');self.fields['search'].bind(text=lambda w,v:self.filter_groups(v))
        self.group=ModernSpinner(text='Chọn nhóm',size_hint_y=None,height=dp(56),option_cls=Option);p.add_widget(self.group)
        self.group.bind(text=lambda *a:self.reset_topics())
        p.add_widget(self.button('Tải chủ đề (Topic)',lambda:self.submit_action(self.load_topics)))
        self.field(p,'topic_search','Tìm chủ đề');self.fields['topic_search'].bind(text=lambda w,v:self.filter_topics(v))
        self.topic=ModernSpinner(text='Toàn nhóm',size_hint_y=None,height=dp(56),option_cls=Option);p.add_widget(self.topic)
        p=self.section(self.scan_page,'02  Phạm vi và bộ lọc');self.field(p,'limit','Số tin nhắn (0 = toàn bộ lịch sử)');self.fields['limit'].text='0'
        p.add_widget(self.button('Quét toàn bộ lịch sử',lambda:setattr(self.fields['limit'],'text','0')))
        self.field(p,'from','Từ ngày YYYY-MM-DD (tùy chọn)');self.field(p,'to','Đến ngày YYYY-MM-DD (tùy chọn)')
        row=BoxLayout(size_hint_y=None,height=dp(52));self.bots=CheckBox(active=True,size_hint_x=.2);row.add_widget(self.bots);row.add_widget(Label(text='Bỏ qua bot'));p.add_widget(row)
        p=self.section(self.scan_page,'03  Thực hiện');p.add_widget(self.button('Bắt đầu quét',lambda:self.submit_action(self.scan)))
        self.progress=ProgressBar(max=100,value=0,size_hint_y=None,height=dp(20));p.add_widget(self.progress)
        p.add_widget(self.button('Dừng quét',lambda:setattr(self,'cancel',True)))
        p=self.section(self.scan_page,'04  Merchant Intelligence');self.field(p,'merchant_limit','Số thương gia (0 = tất cả)');self.fields['merchant_limit'].text='0'
        self.field(p,'workers','Luồng thương gia (1–8)');self.fields['workers'].text='4'
        p.add_widget(self.button('Phân tích bot thương gia',lambda:self.submit_action(self.merchant)))
        p.add_widget(self.button('Nhập Excel / JSON đã quét',self.import_old))
        p.add_widget(self.button('Tiếp tục phân tích đã lưu',lambda:self.submit_action(self.resume_merchant)))
        p.add_widget(self.button('Dừng phân tích',lambda:setattr(self,'cancel',True)))
        p=self.page('result');self.heading(p,'Kết quả phân tích')
        self.tabs=BoxLayout(size_hint_y=None,height=dp(52),spacing=dp(4));p.add_widget(self.tabs)
        for title,key in [('Người gửi','senders'),('Lặp lại','repeats'),('Nội dung','content'),('Bot','merchant')]:
            self.tabs.add_widget(self.button(title,lambda k=key:self.display(k)))
        self.summary=Label(text='Chưa có kết quả',size_hint_y=None,height=dp(72),font_size='18sp',halign='center');rounded(self.summary,SURFACE);p.add_widget(self.summary)
        self.output=TextInput(readonly=True,size_hint_y=None,height=dp(420),background_color=(.125,.169,.231,1),padding=[dp(12),dp(12)],foreground_color=(1,1,1,1));p.add_widget(self.output)
        for ext in ('xlsx','csv','json'):
            p.add_widget(self.button('Lưu / chia sẻ '+ext.upper(),lambda e=ext:self.share(e)))
        p=self.page('history');self.heading(p,'Lịch sử xuất file')
        self.history=BoxLayout(orientation='vertical',size_hint_y=None,spacing=dp(8));self.history.bind(minimum_height=self.history.setter('height'));p.add_widget(self.history)
        return root
    def section(self,parent,title):
        if title.startswith('01'):self.scan_page=parent
        card=BoxLayout(orientation='vertical',size_hint_y=None,padding=dp(12),spacing=dp(9));card.bind(minimum_height=card.setter('height'));rounded(card,get_color_from_hex('#182230'),20);parent.add_widget(card)
        label=Label(text=title,color=MUTED,font_size='14sp',size_hint_y=None,height=dp(28),halign='left',valign='middle');label.bind(size=lambda w,v:setattr(w,'text_size',v));card.add_widget(label);return card
    def page(self,key):
        screen=Screen(name=key); scroll=ScrollView();p=BoxLayout(orientation='vertical',size_hint_y=None,spacing=dp(10),padding=dp(4));p.bind(minimum_height=p.setter('height'));scroll.add_widget(p);screen.add_widget(scroll);self.manager.add_widget(screen);return p
    def heading(self,p,t):
        w=Label(text='[b]'+t+'[/b]',markup=True,font_size='23sp',size_hint_y=None,height=dp(48),halign='left',valign='middle');w.bind(size=lambda a,v:setattr(a,'text_size',v));p.add_widget(w)
    def button(self,t,fn):
        tone='primary' if t in ('Bắt đầu quét','Đăng nhập','Gửi mã / Kết nối lại','Lưu / chia sẻ XLSX') else ('danger' if t in ('Dừng quét','Đăng xuất') else 'secondary')
        b=ModernButton(text=t,tone=tone,size_hint_y=None,height=dp(54),font_size='15sp');b.bind(on_release=lambda *_:fn());return b
    def field(self,p,k,h,secret=False):
        w=TextInput(hint_text=h,password=secret,multiline=False,size_hint_y=None,height=dp(54),padding=[dp(12),dp(15)],font_size='16sp',background_normal='',background_active='',background_color=(.125,.169,.231,1),foreground_color=(1,1,1,1),hint_text_color=(.7,.75,.8,1));label=Label(text=h,color=MUTED,font_size='14sp',size_hint_y=None,height=dp(25),halign='left',valign='middle');label.bind(size=lambda a,v:setattr(a,'text_size',v));p.add_widget(label);self.fields[k]=w;p.add_widget(w)
    def go(self,k):
        self.manager.current=k
        for key,b in self.nav_buttons.items():b.select(key==k)
        if k=='history':self.refresh_history()
    def filter_groups(self,v):
        self.group.values=[k for k in self.groups if v.casefold() in k.casefold()]
    def filter_topics(self,v):
        self.topic.values=['Toàn nhóm']+[k for k in self.topics if v.casefold() in k.casefold()]
    def reset_topics(self):
        self.topics={};self.topic.text='Toàn nhóm';self.filter_topics('')
    def submit_action(self,action):
        if self.busy:return
        if self.loop is None:
            try:
                self.loop=asyncio.new_event_loop()
                threading.Thread(target=self.loop.run_forever,daemon=True).start()
            except Exception as e:
                self.show('Async init: '+str(e)); return
        self.busy=True
        data={k:w.text.strip() for k,w in self.fields.items()}; data['group']=self.group.text; data['topic']=self.topic.text; data['bots']=self.bots.active
        async def job():
            try: await action(data)
            except Exception as e:self.show(type(e).__name__+': '+str(e))
            finally: self.busy=False
        asyncio.run_coroutine_threadsafe(job(),self.loop)
    def show(self,s): Clock.schedule_once(lambda dt:setattr(self.status,'text',s))
    async def connect(self,d):
        from telethon import TelegramClient
        if self.client: await self.client.disconnect()
        self.need_password=False
        self.client=TelegramClient(os.path.join(self.user_data_dir,'telegram'),int(d['id']),d['hash'])
        await self.client.connect()
        if await self.client.is_user_authorized():self.show('Đã kết nối');Clock.schedule_once(lambda dt:self.go('scan'));return
        await self.client.send_code_request(d['phone']);self.show('Đã gửi mã xác nhận')
    async def login(self,d):
        from telethon.errors import SessionPasswordNeededError
        if not self.client:raise ValueError('Hãy gửi mã xác nhận trước')
        if not await self.client.is_user_authorized():
            if not self.need_password:
                try: await self.client.sign_in(d['phone'],d['code'])
                except SessionPasswordNeededError:self.need_password=True
            if self.need_password:
                if not d['password']:self.show('Nhập mật khẩu 2FA rồi đăng nhập lại');return
                await self.client.sign_in(password=d['password']);self.need_password=False
        self.show('Đã đăng nhập');Clock.schedule_once(lambda dt:self.go('scan'))
        Clock.schedule_once(lambda dt:self.clear_secrets())
    def clear_secrets(self):
        self.fields['code'].text=''; self.fields['password'].text=''

    async def load(self,d):
        if not self.client or not await self.client.is_user_authorized():raise ValueError('Cần đăng nhập')
        self.groups={f'{x.name} [{x.id}]':x.entity for x in await self.client.get_dialogs() if x.is_group}
        Clock.schedule_once(lambda dt:self.filter_groups(''));self.show(f'{len(self.groups)} nhóm')
    async def load_topics(self,d):
        from telethon import functions
        entity=self.groups[d['group']]
        if not getattr(entity,'forum',False):self.show('Nhóm không có Topic');return
        topics={};offset_date=None;offset_id=0;offset_topic=0
        while True:
            import inspect
            namespace=functions.messages if hasattr(functions.messages,'GetForumTopicsRequest') else functions.channels
            request=namespace.GetForumTopicsRequest
            target='peer' if 'peer' in inspect.signature(request).parameters else 'channel'
            result=await self.client(request(**{target:entity},offset_date=offset_date,offset_id=offset_id,offset_topic=offset_topic,limit=100))
            batch=[t for t in result.topics if hasattr(t,'title')]
            for t in batch:topics[f'{t.title} [{t.id}]']=t.id
            if len(result.topics)<100 or not batch:break
            t=batch[-1]; cursor=(t.date,t.top_message,t.id)
            if cursor==(offset_date,offset_id,offset_topic):break
            offset_date,offset_id,offset_topic=cursor
        self.topics=topics;Clock.schedule_once(lambda dt:self.filter_topics(''));self.show(f'{len(topics)} chủ đề')
    async def scan(self,d):
        entity=self.groups[d['group']];limit=int(d['limit'] or 0)
        if limit<0:raise ValueError('Nhập 0 để quét toàn bộ hoặc số dương')
        topic=self.topics.get(d['topic'])
        if d['topic']!='Toàn nhóm' and topic is None:raise ValueError('Chọn lại Topic')
        def date(v):return datetime.strptime(v,'%Y-%m-%d').replace(tzinfo=timezone.utc).date() if v else None
        lo,hi=date(d['from']),date(d['to'])
        if lo and hi and lo>hi:raise ValueError('Khoảng ngày không hợp lệ')
        self.cancel=False; totals=Counter(); per=defaultdict(Counter); contents=Counter(); authors=defaultdict(set); names={}; raw=[]; seen=0; originals={}
        kwargs={'reply_to':topic} if topic is not None else {}
        async for m in self.client.iter_messages(entity,limit=limit or None,**kwargs):
            if self.cancel:break
            seen+=1
            if seen%25==0:
                percent=min(100,seen*100/limit) if limit else 0;Clock.schedule_once(lambda dt,p=percent:setattr(self.progress,'value',p));self.show(f'Đã đọc {seen}/{limit}' if limit else f'Đã đọc {seen} tin nhắn (toàn bộ lịch sử)')
            if lo and m.date.date()<lo:break
            if hi and m.date.date()>hi:continue
            if m.action or m.sender_id is None:continue
            uid=m.sender_id
            if uid not in names:
                s=m.sender or await m.get_sender()
                names[uid]=(' '.join(filter(None,[getattr(s,'first_name',None),getattr(s,'last_name',None)])) or getattr(s,'title',None) or str(uid),getattr(s,'username','') or '',bool(getattr(s,'bot',False)))
            name,user,bot=names[uid]
            if d['bots'] and bot:continue
            text=m.raw_text or '';t=' '.join(text.casefold().split());totals[uid]+=1
            if t:per[uid][t]+=1;contents[t]+=1;authors[t].add(uid);originals.setdefault(t,text)
            link=f'https://t.me/{entity.username}/{m.id}' if getattr(entity,'username',None) else (f'https://t.me/c/{entity.id}/{m.id}' if hasattr(entity,'megagroup') else '')
            raw.append([m.id,m.date.isoformat(),str(uid),name,user,text,link])
        senders=[[str(u),names[u][0],names[u][1],n] for u,n in totals.most_common()]
        repeats=[[str(u),names[u][0],originals[t],n,n-1] for u,c in per.items() for t,n in c.items() if n>1];repeats.sort(key=lambda x:-x[3])
        content=[[originals[t],n,len(authors[t])] for t,n in contents.most_common() if n>1]
        near=[]; candidates=[t for t,n in contents.most_common(150) if len(t)>=20]
        for i,a in enumerate(candidates):
            for b in candidates[i+1:]:
                if min(len(a),len(b))/max(len(a),len(b))<.85:continue
                ratio=SequenceMatcher(None,a[:1000],b[:1000]).ratio()
                if ratio>=.85:near.append([originals[a],originals[b],round(ratio,3),contents[a]+contents[b]])
        tables={'01_Tong_quan':[['Nhóm','Topic','Tin nhắn','Người gửi','Đã đọc','Dừng sớm'],[d['group'],d['topic'],len(raw),len(totals),seen,self.cancel]],'02_Top_nguoi_gui':[['ID','Tên','Username','Số tin'],*senders],'03_Top_lap_lai':[['ID','Tên','Nội dung','Số lần','Lượt lặp'],*repeats],'04_Noi_dung_lap':[['Nội dung','Số lần','Người gửi'],*content],'05_Du_lieu_goc':[['ID tin','UTC','ID người gửi','Tên','Username','Nội dung','Link'],*raw],'06_Bai_dang_gan_giong':[['Nội dung A','Nội dung B','Độ giống','Tổng lượt'],*near]}
        self.scan_tables=tables
        self.last=self.export(tables)
        self.results={'senders':senders,'repeats':repeats,'content':content}
        summary=f'{len(raw):,} tin nhắn   |   {len(totals):,} người gửi'
        Clock.schedule_once(lambda dt:setattr(self.summary,'text',summary))
        Clock.schedule_once(lambda dt:self.finish());self.show('Đã xuất dữ liệu'+(' (quét dừng sớm)' if self.cancel else ''))
    async def merchant(self,d):
        import math, sqlite3, hashlib, time
        from telethon import functions, types
        from telethon.errors import FloodWaitError
        if not self.client or not await self.client.is_user_authorized():raise ValueError('Cần đăng nhập')
        tables=getattr(self,'scan_tables',None)
        if not tables:raise ValueError('Quét nhóm trước')
        limit=int(d['merchant_limit'] or 0)
        if limit<0:raise ValueError('Nhập 0 hoặc số dương')
        self.cancel=False
        self.client.flood_sleep_threshold=0
        candidates=defaultdict(list)
        pattern=re.compile(r'\b(?:bán|giá|order|sale|mở bán|cung cấp|nhận nâng cấp|ib mua|inbox mua)\b|\d+\s*(?:k\b|đ\b|vnd\b|usd\b)',re.I)
        for row in tables['05_Du_lieu_goc'][1:]:
            if row[4] and pattern.search(row[5]):candidates[row[2]].append(row)
        def stats(rows):
            days={datetime.fromisoformat(x[1]).date() for x in rows}
            span=(max(days)-min(days)).days+1
            score=50*min(span/365,1)+30*len(days)/span*min(span/30,1)+20*min(math.log1p(len(rows))/math.log1p(500),1)
            return span,len(days),round(score,2)
        selected=sorted(candidates.values(),key=lambda x:stats(x)[2],reverse=True)[:limit or None]
        links=re.compile(r'(?:@|(?:https?://)?t\.me/)([A-Za-z][A-Za-z0-9_]{3,31})',re.I)
        cache={}; merchants=[]; details=[]
        db=sqlite3.connect(os.path.join(self.user_data_dir,'merchant.sqlite'))
        db.execute('CREATE TABLE IF NOT EXISTS checkpoint (job TEXT, uid TEXT, merchant TEXT, details TEXT, PRIMARY KEY(job,uid))')
        db.execute('CREATE TABLE IF NOT EXISTS snapshots (stamp TEXT, bot TEXT, mau INTEGER, username TEXT)')
        db.execute('CREATE TABLE IF NOT EXISTS pending (id INTEGER PRIMARY KEY, data TEXT, settings TEXT)')
        job=hashlib.sha256(json.dumps([tables,limit],ensure_ascii=False).encode()).hexdigest()
        db.execute('INSERT OR REPLACE INTO pending VALUES (1,?,?)',(json.dumps(tables,ensure_ascii=False),json.dumps({'merchant_limit':str(limit)})))
        if not d.get('resume'):db.execute('DELETE FROM checkpoint WHERE job=?',(job,))
        if d.get('resume') and getattr(self,'imported_merchants',None):
            old_rows,old_details=self.imported_merchants
            by_id=defaultdict(list)
            for x in old_details:by_id[str(x[0])].append(x)
            allowed={str(x[0][2]) for x in selected}
            for x in old_rows:
                uid=str(x[1])
                if uid in allowed and x[12]=='OK':
                    db.execute('INSERT OR IGNORE INTO checkpoint VALUES (?,?,?,?)',(job,uid,json.dumps(x[1:]),json.dumps(by_id[uid])))
            self.imported_merchants=None
            db.execute('DELETE FROM imported WHERE id=1')
        db.commit()
        saved={u:(json.loads(m),json.loads(t)) for u,m,t in db.execute('SELECT uid,merchant,details FROM checkpoint WHERE job=?',(job,))}
        stamp=datetime.now(timezone.utc).isoformat()
        db.execute('CREATE TABLE IF NOT EXISTS wait_state (job TEXT PRIMARY KEY, until REAL)')
        db.commit()
        reason='Hoàn thành'
        total=len(selected)
        for old,old_details in saved.values():
            for x in old_details:
                if x[3] in ('Bot','Kênh/nhóm','Khác'):cache[x[2]]=(x[3],x[4],x[5])
        def progress(n):
            Clock.schedule_once(lambda dt,p=100*n/max(total,1):setattr(self.progress,'value',p))
            self.show(f'Đã lưu {n}/{total} thương gia')
        async def wait_until(until):
            while not self.cancel and time.time()<until:
                self.show(f'Đã lưu {len(saved)}/{total} | Telegram chờ {max(1,math.ceil(until-time.time()))}s')
                await asyncio.sleep(min(1,max(0,until-time.time())))
            return not self.cancel
        pending_wait=db.execute('SELECT until FROM wait_state WHERE job=?',(job,)).fetchone()
        progress(len(saved))
        if pending_wait:await wait_until(pending_wait[0])
        workers=int(d.get('workers') or 4)
        if not 1<=workers<=8:raise ValueError('Chọn 1–8 luồng')
        cooldown=pending_wait[0] if pending_wait else 0
        gate=asyncio.Lock()
        next_request=0.0
        async def call(fn):
            nonlocal reason,cooldown,next_request
            retries=0
            while not self.cancel:
                try:
                    async with gate:
                        if not await wait_until(cooldown):return None
                        await asyncio.sleep(max(0,next_request-time.monotonic()))
                        if self.cancel:return None
                        next_request=time.monotonic()+0.8
                    result=await fn()
                    return result
                except FloodWaitError as e:
                    cooldown=max(cooldown,time.time()+e.seconds+2)
                    until=cooldown
                    db.execute('INSERT OR REPLACE INTO wait_state VALUES (?,?)',(job,until));db.commit()
                    reason=f'FloodWait {e.seconds}s'
                    if not await wait_until(until):return None
                    if time.time()>=cooldown:
                        db.execute('DELETE FROM wait_state WHERE job=?',(job,));db.commit()
                        reason='Hoàn thành'
                except (OSError, asyncio.TimeoutError) as e:
                    retries+=1
                    if retries>=4:
                        reason='Lỗi mạng: '+str(e);self.cancel=True;return None
                    self.show(f'Mất kết nối, thử lại {retries}/3')
                    await asyncio.sleep(5*retries)
            return None
        async def process(rows):
            if self.cancel:return
            row=rows[0];uid,name,user=row[2:5];span,days,score=stats(rows)
            uid=str(uid)
            if uid in saved:
                return
            local_details=[]
            bio='';status='OK';bots=[];channels=[]
            try:
                person=await call(lambda:self.client.get_entity(user))
                if person is None:return
                if str(person.id)!=uid:raise ValueError('Username đã đổi chủ hoặc ID không khớp')
                full=await call(lambda:self.client(functions.users.GetFullUserRequest(person)))
                if full is None:return
                bio=full.full_user.about or ''
                refs=list(dict.fromkeys([x.lower() for x in links.findall(bio)]+[x.lower() for row in rows for x in links.findall(row[5]) if x.lower().endswith('bot')]))[:20]
                for ref in refs:
                    if self.cancel:break
                    try:
                        if ref not in cache:
                            target=await call(lambda:self.client.get_entity(ref))
                            if target is None:break
                            if isinstance(target,types.User) and target.bot:
                                active=getattr(target,'bot_active_users',None)
                                cache[ref]=('Bot',active,str(target.id))
                            elif isinstance(target,types.Channel):
                                info=await call(lambda:self.client(functions.channels.GetFullChannelRequest(target)))
                                cache[ref]=('Kênh/nhóm',getattr(info.full_chat,'participants_count',None) if info else None,str(target.id))
                            else:cache[ref]=('Khác',None,str(target.id))
                        kind,count,target_id=cache[ref]
                        local_details.append([uid,user,ref,kind,count,target_id,'https://t.me/'+ref,'OK' if count is not None else 'Không công khai'])
                        if kind=='Bot':bots.append((ref,count,target_id))
                        if kind=='Kênh/nhóm':channels.append((ref,count,target_id))
                    except FloodWaitError:raise
                    except Exception as e:local_details.append([uid,user,ref,'Lỗi',None,'','https://t.me/'+ref,type(e).__name__])
            except FloodWaitError as e:
                status=f'FloodWait {e.seconds}s';self.cancel=True
            except Exception as e:status=type(e).__name__+': '+str(e)
            mau=max((x[1] for x in bots if x[1] is not None),default=None)
            members=max((x[1] for x in channels if x[1] is not None),default=None)
            if self.cancel:
                return
            merchant=[uid,name,user,len(rows),span,days,score,mau,members,', '.join(x[0] for x in bots),', '.join(x[0] for x in channels),status]
            db.execute('INSERT OR REPLACE INTO checkpoint VALUES (?,?,?,?)',(job,uid,json.dumps(merchant),json.dumps(local_details)))
            for ref,count,bid in bots:
                if count is not None:db.execute('INSERT INTO snapshots VALUES (?,?,?,?)',(stamp,bid,count,ref))
            db.commit()
            saved[uid]=(merchant,local_details)
            progress(len(saved))
        queue=iter(selected)
        async def worker():
            while not self.cancel:
                rows=next(queue,None)
                if rows is None:return
                await process(rows)
        await asyncio.gather(*(worker() for _ in range(workers)))
        if self.cancel and reason=='Hoàn thành':reason='Người dùng dừng hoặc hủy'
        if len(saved)<total and reason=='Hoàn thành':reason='Chưa hoàn thành'
        merchants=[v[0] for v in saved.values()]
        details=[x for v in saved.values() for x in v[1]]
        merchants.sort(key=lambda x:(x[7] is not None,x[7] or 0,x[6]),reverse=True)
        ranked=[[i+1,*x] for i,x in enumerate(merchants)]
        out=dict(tables)
        out['07_Thuong_gia']=[['Hạng','ID','Tên','Username','Bài nghi bán','Ngày thâm niên','Ngày đăng','Điểm hoạt động','MAU bot lớn nhất','Thành viên kênh lớn nhất','Bot','Kênh','Trạng thái'],*ranked]
        out['08_Bot_kenh']=[['ID thương gia','Username','Username liên kết','Loại','Số người','ID liên kết','Link','Trạng thái'],*details]
        out['10_Top_hoat_dong']=[['ID','Tên','Username','Bài nghi bán','Ngày thâm niên','Ngày đăng','Điểm hoạt động','MAU','Thành viên','Bot','Kênh','Trạng thái'],*sorted(merchants,key=lambda x:x[6],reverse=True)]
        grouped=defaultdict(list)
        for x in details:
            if x[3]=='Bot':grouped[x[5]].append(x)
        out['11_Bot_rieng_biet']=[['ID bot','Username','MAU','Thương gia liên kết'],*sorted([[bid,rs[0][2],max((x[4] for x in rs if x[4] is not None),default=None),', '.join(sorted({x[1] or x[0] for x in rs}))] for bid,rs in grouped.items()],key=lambda x:(x[2] is not None,x[2] or 0),reverse=True)]
        out['12_Lich_su_MAU']=[['UTC','ID bot','MAU','Username'],*list(db.execute('SELECT DISTINCT stamp,bot,mau,username FROM snapshots ORDER BY stamp DESC'))]
        db.close()
        out['09_Phuong_phap']=[['Ghi chú'],['Xếp theo MAU bot lớn nhất, sau đó điểm hoạt động. Thiếu MAU không phải 0.'],['Bài bán nhận diện bằng từ khóa; không xác minh giao dịch.'],['Bot chung nhận diện bằng ID liên kết; không cộng MAU giữa các bot.'],['Đọc bio và bot trong bài đăng, tối đa 20 liên kết; không chứng minh quyền sở hữu.'],[datetime.now(timezone.utc).isoformat()]]
        out['13_Tien_do']=[['Trạng thái','Đã lưu','Tổng ứng viên','UTC'],[reason,len(saved),total,datetime.now(timezone.utc).isoformat()]]
        self.last=self.export(out)
        if not hasattr(self,'results'):self.results={}
        self.results['merchant']=[[x[0],x[2], '@'+x[3], 'MAU: '+str(x[8] if x[8] is not None else 'N/A'), 'Bot: '+x[10], 'Điểm: '+str(x[7])] for x in ranked]
        Clock.schedule_once(lambda dt:self.go('result'))
        Clock.schedule_once(lambda dt:self.display('merchant'))
        self.show(f'Đã lưu {len(ranked)}/{total} | {reason}')
    async def resume_merchant(self,d):
        import sqlite3
        path=os.path.join(self.user_data_dir,'merchant.sqlite')
        if not os.path.isfile(path):raise ValueError('Chưa có tiến độ lưu')
        with sqlite3.connect(path) as db:
            row=db.execute('SELECT data,settings FROM pending WHERE id=1').fetchone()
            db.execute('CREATE TABLE IF NOT EXISTS imported (id INTEGER PRIMARY KEY, merchants TEXT, details TEXT)')
            imported=db.execute('SELECT merchants,details FROM imported WHERE id=1').fetchone()
            if imported:self.imported_merchants=(json.loads(imported[0]),json.loads(imported[1]))
        if not row:raise ValueError('Chưa có tiến độ lưu')
        self.scan_tables=json.loads(row[0]);d.update(json.loads(row[1]));d['resume']=True
        await self.merchant(d)
    def finish(self):
        self.progress.value=100;self.go('result');self.display('senders');self.share('xlsx')
    def display(self,k):
        rows=getattr(self,'results',{}).get(k,[])
        if k=='merchant':
            self.output.text='\n\n'.join(f'{row[0]}. {row[1]} {row[2]}\n{row[3]} | {row[5]}\n{row[4]}' for row in rows)
        else:self.output.text='\n\n'.join(' | '.join(map(str,row)) for row in rows)
        self.output.cursor=(0,0)
        self.output.scroll_y=0
        Clock.schedule_once(lambda dt:setattr(self.output,'scroll_y',0),.1)
    def export(self,tables):
        from openpyxl import Workbook
        from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
        from openpyxl.styles import Font
        folder=os.path.join(self.user_data_dir,'exports');os.makedirs(folder,exist_ok=True)
        base=os.path.join(folder,datetime.now().strftime('Telegram_%Y%m%d_%H%M%S_%f'))
        wb=Workbook(write_only=True)
        from openpyxl.cell import WriteOnlyCell
        for name,rows in tables.items():
            ws=wb.create_sheet(name);ws.freeze_panes='A2'
            for i,row in enumerate(rows):
                cells=[]
                for v in row:
                    if isinstance(v,str):v=ILLEGAL_CHARACTERS_RE.sub('',v)[:32767]
                    c=WriteOnlyCell(ws,value=v)
                    if isinstance(v,str):c.data_type='s'
                    if i==0:c.font=Font(bold=True)
                    cells.append(c)
                ws.append(cells)
        wb.save(base+'.xlsx')
        with open(base+'.json','w',encoding='utf-8') as f:json.dump(tables,f,ensure_ascii=False)
        with open(base+'.csv','w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f)
            for row in tables['05_Du_lieu_goc']:
                w.writerow([("'"+v) if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v for v in row])
        return base
    def import_old(self):
        if self.busy:self.show('Đang chạy tác vụ');return
        try:
            from jnius import autoclass
            from android import activity
            Intent=autoclass('android.content.Intent')
            a=autoclass('org.kivy.android.PythonActivity').mActivity
            intent=Intent(Intent.ACTION_OPEN_DOCUMENT);intent.addCategory(Intent.CATEGORY_OPENABLE);intent.setType('*/*')
            def result(request,code,data):
                if request!=772:return
                activity.unbind(on_activity_result=result)
                if code!=-1 or data is None:return
                self.busy=True
                def worker():
                    path=os.path.join(self.user_data_dir,'import.tmp')
                    try:
                        stream=a.getContentResolver().openInputStream(data.getData())
                        out=autoclass('java.io.FileOutputStream')(path)
                        buf=bytearray(65536);total=0
                        try:
                            while True:
                                n=stream.read(buf)
                                if n<0:break
                                total+=n
                                if total>100*1024*1024:raise ValueError('File vượt 100 MB')
                                out.write(buf,0,n)
                        finally:out.close();stream.close()
                        self.load_old(path)
                    except Exception as e:self.show('Nhập lỗi: '+str(e))
                    finally:
                        if os.path.exists(path):os.remove(path)
                        self.busy=False
                threading.Thread(target=worker,daemon=True).start()
            activity.bind(on_activity_result=result);a.startActivityForResult(intent,772)
        except Exception as e:self.show(str(e))
    def load_old(self,path):
        import zipfile, sqlite3
        if zipfile.is_zipfile(path):
            from openpyxl import load_workbook
            with open(path,'rb') as src:
                wb=load_workbook(src,read_only=True,data_only=True)
                try:tables={ws.title:[list(row) for row in ws.values] for ws in wb}
                finally:wb.close()
        else:
            with open(path,encoding='utf-8-sig') as src:tables=json.load(src)
        required=['01_Tong_quan','05_Du_lieu_goc']
        if not isinstance(tables,dict) or any(k not in tables for k in required):raise ValueError('Cần Excel/JSON xuất từ Telegram Analyzer')
        raw=tables['05_Du_lieu_goc']
        if not raw or len(raw[0])!=7:raise ValueError('Sai cấu trúc dữ liệu gốc')
        for row in raw[1:]:
            if len(row)!=7:raise ValueError('Sai cấu trúc tin nhắn')
            row[2]=str(row[2]);row[4]=str(row[4] or '');row[5]=str(row[5] or '')
            datetime.fromisoformat(row[1])
        old=tables.get('07_Thuong_gia',[])
        details=tables.get('08_Bot_kenh',[])
        if old and any(len(x)!=13 for x in old):raise ValueError('Sai cấu trúc thương gia')
        if details and any(len(x)!=8 for x in details):raise ValueError('Sai cấu trúc bot')
        base={k:v for k,v in tables.items() if k[:2] in ('01','02','03','04','05','06')}
        self.scan_tables=base
        self.imported_merchants=(old[1:],details[1:]) if old else None
        with sqlite3.connect(os.path.join(self.user_data_dir,'merchant.sqlite')) as db:
            db.execute('CREATE TABLE IF NOT EXISTS pending (id INTEGER PRIMARY KEY, data TEXT, settings TEXT)')
            db.execute('INSERT OR REPLACE INTO pending VALUES (1,?,?)',(json.dumps(base,ensure_ascii=False),json.dumps({'merchant_limit':'0'})))
            db.execute('CREATE TABLE IF NOT EXISTS imported (id INTEGER PRIMARY KEY, merchants TEXT, details TEXT)')
            db.execute('INSERT OR REPLACE INTO imported VALUES (1,?,?)',(json.dumps(old[1:]),json.dumps(details[1:])))
        self.show(f'Đã nhập {len(raw)-1} tin nhắn, {max(0,len(old)-1)} thương gia. Chọn Tiếp tục phân tích đã lưu.')
    def share(self,ext,base=None):
        base=base or self.last
        if not base:self.show('Chưa có dữ liệu');return
        try:
            from jnius import autoclass
            from android import activity
            Intent=autoclass('android.content.Intent'); PythonActivity=autoclass('org.kivy.android.PythonActivity')
            a=PythonActivity.mActivity
            intent=Intent(Intent.ACTION_CREATE_DOCUMENT);intent.addCategory(Intent.CATEGORY_OPENABLE)
            intent.setType({'xlsx':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','csv':'text/csv','json':'application/json'}[ext]);intent.putExtra(Intent.EXTRA_TITLE,os.path.basename(base+'.'+ext))
            def result(request,code,data):
                if request!=771:return
                activity.unbind(on_activity_result=result)
                if code!=-1 or data is None:return
                try:
                    stream=a.getContentResolver().openOutputStream(data.getData())
                    with open(base+'.'+ext,'rb') as f:
                        while True:
                            chunk=f.read(65536)
                            if not chunk:break
                            stream.write(bytearray(chunk))
                    stream.close();self.show('Đã lưu file')
                except Exception as e:self.show(str(e))
            activity.bind(on_activity_result=result);a.startActivityForResult(intent,771)
        except Exception as e:self.show(str(e))
    def refresh_history(self):
        self.history.clear_widgets();folder=os.path.join(self.user_data_dir,'exports')
        if not os.path.isdir(folder):return
        for name in sorted(os.listdir(folder),reverse=True):
            if name.endswith('.xlsx'):
                base=os.path.join(folder,name[:-5]);self.history.add_widget(self.button(name,lambda b=base:self.share('xlsx',b)))
    async def logout(self,d):
        if self.client:await self.client.log_out();self.client=None
        self.groups={};self.topics={};Clock.schedule_once(lambda dt:self.go('login'));self.show('Đã đăng xuất')
if __name__=='__main__':Analyzer().run()
