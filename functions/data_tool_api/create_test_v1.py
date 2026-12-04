import zipfile
import os

zippath = os.path.join(os.environ['TEMP'], 'test_func_v1.zip')

with zipfile.ZipFile(zippath, 'w', zipfile.ZIP_DEFLATED) as zf:
    zf.writestr('host.json', '{"version": "2.0"}')
    zf.writestr('requirements.txt', '')
    zf.writestr('HttpTrigger/__init__.py', 
'''import logging
import azure.functions as func

def main(req: func.HttpRequest) -> func.HttpResponse:
    logging.info('Python HTTP trigger function processed a request.')
    return func.HttpResponse("Hello v1!", status_code=200)
''')
    zf.writestr('HttpTrigger/function.json', '''{
  "scriptFile": "__init__.py",
  "bindings": [
    {
      "authLevel": "anonymous",
      "type": "httpTrigger",
      "direction": "in",
      "name": "req",
      "methods": ["get"]
    },
    {
      "type": "http",
      "direction": "out",
      "name": "$return"
    }
  ]
}''')

print(f'Created: {zippath} ({os.path.getsize(zippath)} bytes)')
