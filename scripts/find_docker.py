import os
import subprocess

lnk = r"C:\Users\HP\Desktop\Docker Desktop.lnk"
ps_cmd = f"(New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}').TargetPath"
res = subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True)
print("Target:", res.stdout.strip())
print("Error:", res.stderr.strip())
