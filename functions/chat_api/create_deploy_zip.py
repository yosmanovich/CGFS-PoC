import zipfile
import os

base = os.path.dirname(os.path.abspath(__file__))
outzip = os.path.join(os.environ['TEMP'], 'chat_api.zip')

root_files = ['function_app.py', 'host.json', 'requirements.txt']
pkg_dir = os.path.join(base, '.linux_packages', 'lib', 'site-packages')

with zipfile.ZipFile(outzip, 'w', zipfile.ZIP_DEFLATED) as zf:
    for f in root_files:
        fp = os.path.join(base, f)
        zf.write(fp, f)
        print(f'  {f}')

    for root, dirs, files in os.walk(pkg_dir):
        dirs[:] = [d for d in dirs if d != '__pycache__']
        for file in files:
            full = os.path.join(root, file)
            rel = os.path.relpath(full, pkg_dir)
            arcname = '.python_packages/lib/site-packages/' + rel.replace('\\', '/')
            zf.write(full, arcname)

    count = len(zf.namelist())

print(f'Created: {outzip} ({os.path.getsize(outzip)} bytes, {count} files)')
