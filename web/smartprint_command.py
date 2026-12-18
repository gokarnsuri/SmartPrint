import os, shutil, subprocess, threading, time
from pathlib import Path
from flask import request, session, jsonify, abort
import cups

COMMANDS = {"restart": ["restart", "smartprint-web.service"], "reboot": ["reboot"], "shutdown": ["poweroff"]}

def register_command(app):
    pending = threading.Lock()
    @app.get('/api/command')
    def command_status():
        if not session.get('founder'): abort(403)
        try:
            temp = f"{int(Path('/sys/class/thermal/thermal_zone0/temp').read_text())/1000:.1f} °C"
        except Exception: temp = 'Unavailable'
        mem = {line.split(':')[0]: int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith(('MemTotal:', 'MemAvailable:'))}
        ram = f"{(mem['MemTotal']-mem['MemAvailable'])/1024:.0f} / {mem['MemTotal']/1024:.0f} MiB"
        disk = shutil.disk_usage('/')
        uptime = int(float(Path('/proc/uptime').read_text().split()[0]))
        try:
            conn = cups.Connection()
            info = conn.getPrinters().get(os.getenv("PRINT_QUEUE","Canon2900"), {})
            printer = {3:'Idle',4:'Processing',5:'Stopped'}.get(info.get('printer-state'),'Unknown')
            jobs = len(conn.getJobs(which_jobs='not-completed'))
        except Exception: printer, jobs = 'Unavailable', 'Unknown'
        return jsonify(temp=temp,ram=ram,storage=f'{disk.used/2**30:.1f} / {disk.total/2**30:.1f} GiB',uptime=f'{uptime//3600}h {uptime%3600//60}m',printer=printer,jobs=jobs)

    @app.post('/api/command')
    def command_action():
        if not session.get('founder'): abort(403)
        if request.headers.get('Origin') != request.host_url.rstrip('/'): abort(403)
        if os.getenv("ENABLE_POWER") != "yes": abort(403)
        data = request.get_json(silent=True)
        action = data.get('action') if isinstance(data,dict) else None
        if not isinstance(action,str) or action not in COMMANDS: abort(400)
        if not pending.acquire(blocking=False): return jsonify(error='A power request is already pending'),409
        try:
            if cups.Connection().getJobs(which_jobs='not-completed'):
                pending.release()
                return jsonify(error='Print jobs are still active. Wait until they finish.'),409
            cmd = ['/usr/bin/sudo','-n','/usr/bin/systemctl'] + COMMANDS[action]
            check = subprocess.run(['/usr/bin/sudo','-n','-l','--']+cmd[2:],capture_output=True,timeout=5)
            if check.returncode: raise RuntimeError('Power permission not configured')
        except Exception:
            pending.release()
            return jsonify(error='Cannot verify queue or power permissions'),503
        def execute():
            try:
                time.sleep(2)
                if not cups.Connection().getJobs(which_jobs='not-completed'):
                    subprocess.run(cmd,check=True,timeout=30)
            except Exception: app.logger.exception('Power action failed')
            finally: pending.release()
        threading.Thread(target=execute,daemon=True).start()
        return jsonify(accepted=True),202
