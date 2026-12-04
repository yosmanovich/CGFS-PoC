import zipfile
import os

staging = os.path.join(os.environ['TEMP'], 'test_func_staging')
zippath = os.path.join(os.environ['TEMP'], 'test_func3.zip')

func_code = '''import azure.functions as func
app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)

@app.route(route="test", methods=["GET"])
def test_function(req: func.HttpRequest) -> func.HttpResponse:
    return func.HttpResponse("Hello from test!", status_code=200)
'''

with zipfile.ZipFile(zippath, 'w', zipfile.ZIP_DEFLATED) as zf:
    zf.writestr('host.json', '{"version": "2.0"}')
    zf.writestr('function_app.py', func_code)
    zf.writestr('requirements.txt', 'azure-functions\n')
    
    # Add azure.functions from linux packages
    pkg_base = os.path.join(staging, '.python_packages', 'lib', 'site-packages')
    if os.path.exists(pkg_base):
        for root, dirs, files in os.walk(pkg_base):
            for f in files:
                full = os.path.join(root, f)
                arcname = '.python_packages/lib/site-packages/' + os.path.relpath(full, pkg_base).replace('\\', '/')
                zf.write(full, arcname)

print(f'Created: {zippath} ({os.path.getsize(zippath)} bytes)')
