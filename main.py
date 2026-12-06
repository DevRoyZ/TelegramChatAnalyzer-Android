import asyncio, threading, os
from collections import Counter, defaultdict
from kivy.app import App
from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.spinner import Spinner

class Analyzer(App):
    def build(self):
        self.loop=None
        self.client=None; self.groups={}; self.busy=False; self.need_password=False
        root=BoxLayout(orientation='vertical',padding=8,spacing=4)
        self.fields={}
        for key,hint,secret in [('id','API ID',False),('hash','API hash',True),('phone','Phone (+84...)',False),('code','Login code',True),('password','2FA password',True),('limit','Message limit (default 5000)',False)]:
            w=TextInput(hint_text=hint,password=secret,multiline=False,size_hint_y=None,height='38dp')
            self.fields[key]=w; root.add_widget(w)
        for title,action in [('1. Send code / reconnect',self.connect),('2. Sign in',self.login),('3. Load groups',self.load),('4. Scan group',self.scan),('Log out',self.logout)]:
            b=Button(text=title,size_hint_y=None,height='38dp'); b.bind(on_release=lambda _,a=action:self.submit_action(a)); root.add_widget(b)
        self.group=Spinner(text='Select group',values=[],size_hint_y=None,height='38dp'); root.add_widget(self.group)
        self.status=Label(text='Ready',size_hint_y=None,height='32dp'); root.add_widget(self.status)
        self.output=TextInput(readonly=True); root.add_widget(self.output)
        return root
    def submit_action(self,action):
        if self.busy:return
        if self.loop is None:
            try:
                self.loop=asyncio.new_event_loop()
                threading.Thread(target=self.loop.run_forever,daemon=True).start()
            except Exception as e:
                self.show('Async init: '+str(e)); return
        self.busy=True
        data={k:w.text.strip() for k,w in self.fields.items()}; data['group']=self.group.text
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
        if await self.client.is_user_authorized():self.show('Already signed in');return
        await self.client.send_code_request(d['phone']);self.show('Code sent')
    async def login(self,d):
        from telethon.errors import SessionPasswordNeededError
        if not self.client:raise ValueError('Send code first')
        if not await self.client.is_user_authorized():
            if not self.need_password:
                try: await self.client.sign_in(d['phone'],d['code'])
                except SessionPasswordNeededError:self.need_password=True
            if self.need_password:
                if not d['password']:self.show('Enter 2FA password and sign in again');return
                await self.client.sign_in(password=d['password']);self.need_password=False
        self.show('Signed in')
        Clock.schedule_once(lambda dt:self.clear_secrets())
    def clear_secrets(self):
        self.fields['code'].text=''; self.fields['password'].text=''
    async def load(self,d):
        if not self.client or not await self.client.is_user_authorized():raise ValueError('Sign in first')
        self.groups={f'{x.name} [{x.id}]':x.entity for x in await self.client.get_dialogs() if x.is_group}
        Clock.schedule_once(lambda dt:setattr(self.group,'values',list(self.groups)))
        self.show(f'{len(self.groups)} groups')
    async def scan(self,d):
        entity=self.groups[d['group']]; limit=int(d['limit'] or 5000)
        if not 1<=limit<=100000:raise ValueError('Limit: 1-100000')
        totals=Counter(); per=defaultdict(Counter); content=Counter(); authors=defaultdict(set); names={}; count=0
        async for m in self.client.iter_messages(entity,limit=limit):
            if m.action or m.sender_id is None:continue
            uid=m.sender_id; totals[uid]+=1; count+=1
            if uid not in names:
                s=m.sender
                names[uid]=(' '.join(filter(None,[getattr(s,'first_name',None),getattr(s,'last_name',None)])) or getattr(s,'title',None) or str(uid))+f' [{uid}]'
            t=' '.join((m.raw_text or '').casefold().split())
            if t:per[uid][t]+=1;content[t]+=1;authors[t].add(uid)
            if count%250==0:self.show(f'Scanned {count}')
        repeats={u:sum(n-1 for n in c.values()) for u,c in per.items()}
        lines=[f'Messages: {count} | Senders: {len(totals)}','\nTOP SENDERS']
        lines += [f'{names[u]}: {n}' for u,n in totals.most_common(100)]
        lines += ['\nTOP REPEATS']+[f'{names[u]}: {n} ({100*n/totals[u]:.1f}%)' for u,n in sorted(repeats.items(),key=lambda x:-x[1])[:100] if n]
        lines += ['\nTOP CONTENT']+[f'{n} times / {len(authors[t])} senders: {t}' for t,n in content.most_common(100) if n>1]
        result='\n'.join(lines);Clock.schedule_once(lambda dt:setattr(self.output,'text',result));self.show('Scan complete')
    async def logout(self,d):
        if self.client:await self.client.log_out();self.client=None
        self.groups={};Clock.schedule_once(lambda dt:self.reset_ui());self.show('Logged out')
    def reset_ui(self):
        self.output.text='';self.group.values=[];self.group.text='Select group';self.clear_secrets()

if __name__=='__main__':Analyzer().run()
