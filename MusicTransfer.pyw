"""Music Transfer desktop interface. Export logic lives in exporter.py."""
import os
import sys
sys.dont_write_bytecode = True
import queue
import threading
import subprocess
import webbrowser
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from datetime import datetime

def load_exporter(root):
    try:
        import exporter
        return exporter
    except Exception as exc:
        messagebox.showerror("Music Transfer",
            "Не удалось загрузить exporter.py. Убедитесь, что оба файла находятся в одной папке.\n"
            "Cannot load exporter.py. Keep both files in the same folder.\n\n"
            + str(exc), parent=root)
        return None

COPY = {
 'ru': ['Экспорт публичных плейлистов', 'Яндекс Музыка  →  CSV  →  Spotify', 'Ссылка на плейлист', 'Папка экспорта', 'Выбрать', 'Экспортировать CSV', 'Открыть папку', 'Импорт в Spotify', 'Готов к экспорту', 'Получение композиций…', 'Сохранение…', 'Экспорт отменён', 'Ошибка', 'Файл уже существует', 'Перезаписать', 'Сохранить копию', 'Отмена', 'Треков', 'Без полных метаданных', 'Сохранено'],
 'en': ['Export public playlists', 'Yandex Music  →  CSV  →  Spotify', 'Playlist URL', 'Export folder', 'Browse', 'Export CSV', 'Open folder', 'Import to Spotify', 'Ready to export', 'Fetching tracks…', 'Saving…', 'Export cancelled', 'Error', 'File already exists', 'Overwrite', 'Save a copy', 'Cancel', 'Tracks', 'Incomplete metadata', 'Saved']}

class App:
    def __init__(self, root):
        self.root = root
        self.lang = 'ru'
        self.folder = Path(__file__).resolve().parent / 'Экспорт плейлистов'
        self.url = tk.StringVar()
        self.destination = tk.StringVar(value=str(self.folder))
        self.status = tk.StringVar(value=COPY[self.lang][8])
        self.details = tk.StringVar(value='—')
        self.events = queue.Queue()
        self.busy = False
        self.history = []
        root.title('Music Transfer')
        root.geometry('700x460'); root.minsize(560, 420); root.maxsize(900, 650)
        self.build()
        root.after(100, self.poll)

    def t(self, i): return COPY[self.lang][i]

    def build(self):
        for w in self.root.winfo_children():
            w.destroy()
        f = ttk.Frame(self.root, padding=16)
        f.pack(fill='both', expand=True)
        f.columnconfigure(0, weight=1)
        self.language = ttk.Button(f, text='EN' if self.lang == 'ru' else 'RU', width=5, command=self.toggle)
        self.language.grid(row=0, column=1, sticky='e')
        ttk.Label(f, text=self.t(2)).grid(row=0, column=0, sticky='w')
        self.entry = ttk.Entry(f, textvariable=self.url)
        self.entry.grid(row=1, column=0, sticky='ew', pady=(5, 14))
        self.paste = ttk.Button(f, text='Вставить' if self.lang == 'ru' else 'Paste', command=self.paste_url)
        self.paste.grid(row=1, column=1, sticky='ew', padx=(8,0), pady=(5,14))
        self.bind_clipboard(self.entry)
        ttk.Label(f, text=self.t(3)).grid(row=2, column=0, sticky='w')
        ttk.Entry(f, textvariable=self.destination, state='readonly').grid(row=3, column=0, sticky='ew', pady=(5,14))
        self.choose = ttk.Button(f, text=self.t(4), command=self.pick)
        self.choose.grid(row=3, column=1, sticky='ew', padx=(8,0), pady=(5,14))
        self.go = ttk.Button(f, text=self.t(5), command=self.start)
        self.go.grid(row=4, column=0, columnspan=2, sticky='ew')
        self.progress = ttk.Progressbar(f, mode='indeterminate')
        self.progress.grid(row=5, column=0, columnspan=2, sticky='ew', pady=(10,6))
        ttk.Label(f, textvariable=self.status, wraplength=500).grid(row=6, column=0, columnspan=2, sticky='w')
        ttk.Label(f, textvariable=self.details, wraplength=500).grid(row=7, column=0, columnspan=2, sticky='w', pady=(4,0))
        logs = ttk.LabelFrame(f, text='Журнал' if self.lang == 'ru' else 'Log', padding=4)
        logs.grid(row=8, column=0, columnspan=2, sticky='nsew', pady=(10,0))
        logs.columnconfigure(0, weight=1); logs.rowconfigure(0, weight=1)
        self.log_view = tk.Text(logs, height=5, width=1, wrap='word', state='disabled', relief='flat')
        self.log_view.grid(row=0, column=0, sticky='nsew')
        scroll = ttk.Scrollbar(logs, orient='vertical', command=self.log_view.yview)
        scroll.grid(row=0, column=1, sticky='ns')
        self.log_view.configure(yscrollcommand=scroll.set)
        self.refresh_log()
        f.rowconfigure(8, weight=1)
        ttk.Separator(f).grid(row=9, column=0, columnspan=2, sticky='ew', pady=(8,10))
        actions = ttk.Frame(f)
        actions.grid(row=10, column=0, columnspan=2, sticky='ew')
        ttk.Button(actions, text=self.t(6), command=self.open_folder).pack(side='left')
        ttk.Button(actions, text=self.t(7), command=lambda: webbrowser.open('https://www.spotify.com/import-music/')).pack(side='right')
        self.entry.focus_set()
        self.entry.bind('<Return>', lambda e: self.start())

    def refresh_log(self):
        self.log_view.configure(state='normal')
        self.log_view.delete('1.0', 'end')
        self.log_view.insert('end', '\n'.join(self.history))
        self.log_view.configure(state='disabled')
        self.log_view.see('end')

    def log(self, text):
        self.history.append(f"[{datetime.now():%H:%M:%S}] {text}")
        self.history = self.history[-1000:]
        self.refresh_log()

    def paste_url(self):
        if self.busy:
            return
        try:
            value = self.root.clipboard_get()
        except tk.TclError:
            return
        self.url.set(value.strip())
        self.entry.icursor('end')
        self.entry.focus_set()

    def bind_clipboard(self, entry):
        def action(name):
            if not self.busy:
                if name == 'all':
                    entry.selection_range(0, 'end')
                    entry.icursor('end')
                else:
                    entry.event_generate(name)
            return 'break'
        shortcuts = {'a':'all', 'c':'<<Copy>>', 'v':'<<Paste>>', 'x':'<<Cut>>',
                     'cyrillic_ef':'all', 'cyrillic_es':'<<Copy>>', 'cyrillic_em':'<<Paste>>', 'cyrillic_che':'<<Cut>>'}
        def control(event):
            name = shortcuts.get(event.keysym.lower())
            # Tk's Cyrillic keysyms may preserve the capital C.
            if name is None:
                name = shortcuts.get(event.keysym)
            if name is None and sys.platform == 'win32':
                name = {65:'all',67:'<<Copy>>',86:'<<Paste>>',88:'<<Cut>>'}.get(event.keycode)
            if name:
                return action(name)
        entry.bind('<Control-KeyPress>', control)
        menu = tk.Menu(entry, tearoff=False)
        labels = ('Вырезать','Копировать','Вставить','Выделить всё') if self.lang == 'ru' else ('Cut','Copy','Paste','Select all')
        for label, name in zip(labels, ('<<Cut>>','<<Copy>>','<<Paste>>','all')):
            menu.add_command(label=label, command=lambda n=name: action(n))
        def popup(event):
            if not self.busy:
                entry.focus_set()
                try:
                    menu.tk_popup(event.x_root, event.y_root)
                finally:
                    menu.grab_release()
            return 'break'
        entry.bind('<Button-3>', popup)

    def toggle(self):
        if self.busy: return
        self.lang='en' if self.lang=='ru' else 'ru'; self.status.set(self.t(8)); self.details.set('—'); self.build()

    def pick(self):
        value=filedialog.askdirectory(parent=self.root)
        if value: self.folder=Path(value); self.destination.set(value)

    def open_folder(self):
        try:
            self.folder.mkdir(parents=True,exist_ok=True)
            if sys.platform=='win32': os.startfile(self.folder)
            else: subprocess.Popen(['open' if sys.platform=='darwin' else 'xdg-open',str(self.folder)])
        except OSError as e: messagebox.showerror(self.t(12),str(e),parent=self.root)

    def set_busy(self, busy):
        self.busy=busy
        for w in (self.go,self.choose,self.language,self.entry,self.paste): w.configure(state='disabled' if busy else 'normal')
        if busy: self.progress.start(12)
        else: self.progress.stop(); self.progress.configure(value=0)

    def run(self, kind, fn):
        def worker():
            try: self.events.put((kind,True,fn()))
            except Exception as e: self.events.put((kind,False,str(e)))
        threading.Thread(target=worker,daemon=True).start()

    def start(self):
        if self.busy: return
        url=self.url.get(); self.set_busy(True); self.status.set(self.t(9)); self.details.set('—')
        self.log(self.t(9))
        self.run('load',lambda:exporter.load_playlist(url))

    def conflict(self, path):
        dialog=tk.Toplevel(self.root); dialog.title(self.t(13)); dialog.transient(self.root); dialog.resizable(False,False)
        result=[None]
        def finish(mode): result[0]=mode; dialog.destroy()
        ttk.Label(dialog,text=self.t(13)).pack(anchor='w',padx=16,pady=(16,5))
        ttk.Label(dialog,text=path.name,wraplength=440).pack(anchor='w',padx=16,pady=(0,12))
        row=ttk.Frame(dialog); row.pack(padx=16,pady=(0,16))
        for i,mode in [(14,'overwrite'),(15,'copy'),(16,None)]:
            ttk.Button(row,text=self.t(i),command=lambda m=mode:finish(m)).pack(side='left',padx=3)
        dialog.protocol('WM_DELETE_WINDOW',lambda:finish(None)); dialog.bind('<Escape>',lambda e:finish(None)); dialog.grab_set(); self.root.wait_window(dialog)
        return result[0]

    def poll(self):
        try: kind,ok,value=self.events.get_nowait()
        except queue.Empty: pass
        else:
            try:
                if not ok: raise RuntimeError(value)
                if kind=='load':
                    count=len(value['tracks']); missing=sum(r['Status']!='ok' for r in value['tracks'])
                    self.details.set(f"{value['name']}  ·  {self.t(17)}: {count}  ·  {self.t(18)}: {missing}")
                    self.log(self.details.get())
                    folder=self.folder; mode='new'
                    if exporter.target_exists(value,folder): mode=self.conflict(exporter.target_path(value,folder))
                    if mode is None: self.status.set(self.t(11)); self.log(self.t(11)); self.set_busy(False)
                    else:
                        self.status.set(self.t(10)); self.log(self.t(10)); self.run('save',lambda:exporter.save_csv(value,folder,mode))
                else: self.status.set(f'{self.t(19)}: {value.name}'); self.log(self.status.get()); self.set_busy(False)
            except Exception as e:
                self.set_busy(False); self.status.set(self.t(12)); self.log(f'{self.t(12)}: {e}'); messagebox.showerror(self.t(12),str(e),parent=self.root)
        self.root.after(100,self.poll)

if __name__=='__main__':
    root=tk.Tk(); root.withdraw()
    exporter = load_exporter(root)
    if exporter is None:
        root.destroy()
    else:
        App(root); root.deiconify(); root.mainloop()
