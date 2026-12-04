import subprocess, json, tempfile, os
from datetime import datetime, timedelta, timezone

import sys

blob_name = sys.argv[1] if len(sys.argv) > 1 else 'deploy/data_tool_api.zip'
func_name = sys.argv[2] if len(sys.argv) > 2 else 'func-ai-demo-data-demo'

# User-delegation SAS max 7 days; use 6 days to be safe
expiry = (datetime.now(timezone.utc) + timedelta(days=6)).strftime('%Y-%m-%dT%H:%M:%SZ')

# Generate SAS
r0 = subprocess.run(['cmd', '/c', 'az', 'storage', 'blob', 'generate-sas',
                     '--account-name', 'stai-demo6lkh37pzfa', '--container-name', 'data-files',
                     '--name', blob_name, '--permissions', 'r', '--expiry', expiry,
                     '--auth-mode', 'login', '--as-user', '-o', 'tsv'],
                    capture_output=True, text=True)
sas = r0.stdout.strip()
if not sas:
    print('SAS generation failed:', r0.stderr)
    sys.exit(1)
url = f'https://stai-demo6lkh37pzfa.blob.core.windows.net/data-files/{blob_name}?{sas}'

# Get current settings
r = subprocess.run(['cmd', '/c', 'az', 'functionapp', 'config', 'appsettings', 'list',
                    '-n', func_name, '-g', 'rg-ai-demo-demo-centralus', '-o', 'json'],
                   capture_output=True, text=True)
current = json.loads(r.stdout)
props = {s['name']: s['value'] for s in current}
props['WEBSITE_RUN_FROM_PACKAGE'] = url

body = json.dumps({'properties': props})
fp = os.path.join(tempfile.gettempdir(), 'settings.json')
with open(fp, 'w') as f:
    f.write(body)

api_url = f'https://management.azure.com/subscriptions/7ea5743b-273e-42fd-b794-fb7291e76d74/resourceGroups/rg-ai-demo-demo-centralus/providers/Microsoft.Web/sites/{func_name}/config/appsettings?api-version=2023-12-01'
r2 = subprocess.run(['cmd', '/c', 'az', 'rest', '--method', 'PUT', '--url', api_url, '--body', f'@{fp}', '-o', 'none'],
                    capture_output=True, text=True)
print('STDERR:', r2.stderr[:300] if r2.stderr else 'none')
print('RC:', r2.returncode)
print('DONE')
