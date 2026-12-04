import zipfile
import os

zippath = os.path.join(os.environ['TEMP'], 'test_func.zip')

with zipfile.ZipFile(zippath, 'w', zipfile.ZIP_DEFLATED) as zf:
    zf.writestr('host.json', '{"version": "2.0"}')
    zf.writestr('function_app.py', 
'''import azure.functions as func
app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)

@app.route(route="test", methods=["GET"])
def test_function(req: func.HttpRequest) -> func.HttpResponse:
    return func.HttpResponse("Hello from test!", status_code=200)
''')
    zf.writestr('requirements.txt', 'azure-functions')

print(f'Created: {zippath} ({os.path.getsize(zippath)} bytes)')
