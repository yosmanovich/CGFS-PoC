import zipfile
import os

base = os.path.dirname(os.path.abspath(__file__))
outzip = os.path.join(os.environ['TEMP'], 'data_tool_api.zip')

# Files to include at root
root_files = ['function_app.py', 'host.json', 'requirements.txt']

# Directories to include
pkg_dir = os.path.join(base, '.linux_packages', 'lib', 'site-packages')

with zipfile.ZipFile(outzip, 'w', zipfile.ZIP_DEFLATED) as zf:
    # Root files
    for f in root_files:
        fp = os.path.join(base, f)
        zf.write(fp, f)
        print(f'  {f}')

    # .python_packages from .linux_packages
    for root, dirs, files in os.walk(pkg_dir):
        # Skip __pycache__
        dirs[:] = [d for d in dirs if d != '__pycache__']
        for file in files:
            full = os.path.join(root, file)
            rel = os.path.relpath(full, pkg_dir)
            arcname = '.python_packages/lib/site-packages/' + rel.replace('\\', '/')
            zf.write(full, arcname)

    # Verify
    count = len(zf.namelist())

print(f'Created: {outzip} ({os.path.getsize(outzip)} bytes, {count} files)')
