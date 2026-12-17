import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from PIL import ImageTk,Image
from pathlib import Path
import threading,queue,webbrowser,os,sys
import transfer as tr

class App:
    def __init__(self,root):
        self.root=root
        self.books=[];self.jobs=queue.Queue();self.busy=False;self.serial=None
        dark='#17362e';cream='#faf6ec';gold='#f6cb85'
        root.title('Reading Room Companion')
        root.geometry('940x610');root.minsize(820,570);root.configure(bg=cream)
        self.icon=ImageTk.PhotoImage(Image.open(Path(__file__).with_name('companion.png')).resize((64,64)))
        root.iconphoto(True,self.icon)
        head=tk.Frame(root,bg=dark);head.pack(fill='x')
        tk.Label(head,image=self.icon,bg=dark).pack(side='left',padx=18,pady=14)
        tk.Label(head,text='Reading Room',fg=cream,bg=dark,font=('Georgia',24)).pack(side='left')
        self.device=tk.Label(head,fg=gold,bg=dark,text='Checking for Quest…',font=('TkDefaultFont',12))
        self.device.pack(side='right',padx=22)
        style=ttk.Style()
        style.theme_use('clam')
        style.configure('TButton',font=('Segoe UI' if os.name=='nt' else 'Helvetica',10),background='#efe8d9',foreground=dark,padding=(10,7),borderwidth=0,focuscolor='#e0d3bf')
        style.map('TButton',background=[('active','#e2d4bd')])
        style.configure('Send.TButton',background=dark,foreground=cream,padding=(18,10))
        style.map('Send.TButton',background=[('disabled','#d7d1c3'),('active','#25614e')],foreground=[('disabled','#605e59')])
        style.configure('Treeview',rowheight=38,background='#fffdf8',fieldbackground='#fffdf8',foreground=dark,borderwidth=0,font=('Segoe UI' if os.name=='nt' else 'Helvetica',11))
        style.configure('Treeview.Heading',padding=(6,9),background='#e8dfcd',foreground=dark,borderwidth=0)
        style.map('Treeview',background=[('selected','#cfe3d8')],foreground=[('selected',dark)])
        style.configure('Horizontal.TProgressbar',troughcolor='#e5dfd1',background='#b77c33',thickness=3,borderwidth=0)
        bar=tk.Frame(root,bg=cream);bar.pack(fill='x',padx=20,pady=15)
        def button(parent,text,fn,side='left'):
            b=ttk.Button(parent,text=text,command=fn)
            b.pack(side=side,padx=3);return b
        self.controls=[button(bar,'Add books…',self.add),button(bar,'Add folder…',self.folder),button(bar,'Remove',self.remove)]
        button(bar,'Setup',lambda:webbrowser.open('https://github.com/AveyCole/Reading-Room-VR#setup'),'right')
        self.controls.append(button(bar,'Locate ADB…',self.locate,'right'))
        button(bar,'Backups',self.backups,'right')
        bottom=tk.Frame(root,bg=cream);bottom.pack(side='bottom',fill='x',padx=20,pady=18)
        self.send=button(bottom,'Add to Quest',self.confirm,'right')
        self.status=tk.Label(bottom,text='Choose DRM-free books or a folder to get started.',anchor='w',justify='left',wraplength=550,fg=dark,bg=cream)
        self.status.pack(side='left')
        self.progress=ttk.Progressbar(root,mode='indeterminate')
        self.progress.pack(side='bottom',fill='x',padx=22)
        body=tk.Frame(root,bg=cream);body.pack(fill='both',expand=True,padx=22,pady=10)
        side=tk.Frame(body,bg='#eee5d3',width=220);side.pack(side='right',fill='y',padx=(12,0));side.pack_propagate(False)
        self.cover=tk.Label(side,bg='#eee5d3',fg=dark,text='Cover preview',font=('Georgia',15),wraplength=180)
        self.cover.pack(expand=True)
        tk.Label(side,text='Shelf genre',fg=dark,bg='#eee5d3').pack()
        self.genre=ttk.Entry(side,width=19);self.genre.pack(pady=(4,12))
        self.genre.bind('<KeyRelease>',self.edit)
        self.send.configure(style='Send.TButton')
        self.list=ttk.Treeview(body,columns=('title','author','genre'),show='headings')
        for key,size in [('title',235),('author',150),('genre',105)]:
            self.list.heading(key,text=key.title(),anchor='w');self.list.column(key,width=size,minwidth=60)
        scroll=ttk.Scrollbar(body,command=self.list.yview);scroll.pack(side='right',fill='y')
        self.list.configure(yscrollcommand=scroll.set);self.list.pack(fill='both',expand=True)
        self.list.bind('<<TreeviewSelect>>',self.preview)
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.poll();self.check()
    def close(self):
        if self.busy:messagebox.showinfo('Working','Wait for this operation to finish before closing.')
        else:self.root.destroy()
    def backups(self):
        p=tr.DATA/'Backups';p.mkdir(exist_ok=True,parents=True)
        if os.name=='nt':os.startfile(p)
        else:tr.subprocess.Popen(['open',str(p)])
    def locate(self):
        p=filedialog.askopenfilename(title='Select adb.exe or adb in platform-tools')
        if p and Path(p).name.lower() in ('adb','adb.exe'):
            tr.DATA.mkdir(exist_ok=True,parents=True);(tr.DATA/'adb-path').write_text(p)
            self.status.config(text='Checking the selected ADB tool…')
    def check(self):
        def worker():
            try:self.jobs.put(('device',tr.detect()))
            except Exception:self.jobs.put(('device',(None,'Check USB connection')))
        if not self.busy and not getattr(self,'checking',False):
            self.checking=True;threading.Thread(target=worker,daemon=True).start()
        self.root.after(4000,self.check)
    def work(self,fn):
        if self.busy:return
        self.busy=True;self.progress.start()
        for b in self.controls+[self.send,self.genre]:b.config(state='disabled')
        def worker():
            try:self.jobs.put(('done',fn(lambda msg:self.jobs.put(('status',msg)))))
            except Exception as e:self.jobs.put(('error',str(e)))
        threading.Thread(target=worker,daemon=True).start()
    def poll(self):
        while not self.jobs.empty():
            what,value=self.jobs.get()
            if what=='device':
                self.checking=False;self.serial,text=value;self.device.config(text=text)
            elif what=='status':self.status.config(text=value)
            elif what=='book':
                i=len(self.books);self.books.append(value)
                self.list.insert('','end',iid=str(i),values=(value['title'],value['author'],value['genre']))
                if i==0:self.list.selection_set('0')
            elif what=='skips':messagebox.showwarning('Skipped books',value)
            else:
                self.busy=False;self.progress.stop();self.progress['value']=0
                for b in self.controls+[self.genre]:b.config(state='normal')
                self.status.config(text=value if what=='done' else 'Could not complete the operation.')
                if what=='error':messagebox.showerror('Reading Room',value)
                self.preview()
        self.send.config(state='normal' if self.serial and self.list.get_children() and not self.busy else 'disabled')
        self.root.after(100,self.poll)
    def preview(self,*_):
        if self.busy:return
        self.genre.delete(0,'end');selected=self.list.selection()
        if not selected:self.cover.config(image='',text='Cover preview');return
        b=self.books[int(selected[0])];self.genre.insert(0,b['genre'])
        self.photo=ImageTk.PhotoImage(b['image']) if b['image'] else ''
        self.cover.config(image=self.photo,text='' if self.photo else b['title'])
    def edit(self,*_):
        for i in self.list.selection():
            genre=self.genre.get().strip()[:60] or 'My books'
            self.books[int(i)]['genre']=genre;self.list.set(i,'genre',genre)
    def remove(self):
        for i in self.list.selection():self.list.delete(i);self.books[int(i)]=None
        self.status.config(text='Removed from this queue only. Quest library unchanged.')
    def add(self):
        paths=filedialog.askopenfilenames(title='Select ebooks')
        if paths:self.load([Path(p) for p in paths])
    def folder(self):
        folder=filedialog.askdirectory()
        if folder:self.load([],Path(folder))
    def load(self,paths,folder=None):
        def prepare(report):
            files=sorted(p for p in folder.rglob('*') if p.is_file() and p.suffix[1:].lower() in tr.lib.FORMATS) if folder else paths
            skipped=[];count=0
            for i,p in enumerate(files):
                report(f'Reading {i+1} of {len(files)} · {p.name}')
                try:
                    if p.suffix[1:].lower() not in tr.lib.FORMATS:raise ValueError('Unsupported format')
                    genre=p.relative_to(folder).parts[0] if folder and len(p.relative_to(folder).parts)>=3 else 'My books'
                    self.jobs.put(('book',tr.convert(p,genre)));count+=1
                except Exception as e:skipped.append(p.name+' — '+str(e)[:120])
            if skipped:self.jobs.put(('skips','\n'.join(skipped[:10])))
            return f'{count} added to queue · {len(skipped)} skipped. Select a book to edit its shelf genre.'
        self.work(prepare)
    def confirm(self):
        books=[self.books[int(i)] for i in self.list.get_children()]
        serial=self.serial
        if serial and books and messagebox.askokcancel('Add to Quest',f'Add up to {len(books)} books? Return your open book first. This closes Reading Room, backs up the imported library on this computer and skips duplicates. Your first import hides the three built-in novels.'):
            self.work(lambda report:tr.sync(serial,books,report))

if __name__=='__main__':
    if os.name=='nt':
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('AVClub.ReadingRoom.Companion')
    root=tk.Tk();app=App(root);root.mainloop()
