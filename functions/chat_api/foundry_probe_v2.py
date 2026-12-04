from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient
import os
import traceback

os.environ.setdefault('OPENAI_API_VERSION', '2024-10-21')

myEndpoint = 'https://ai-demo-mvp-foundry.services.ai.azure.com/api/projects/ai-demo-mvp-foundry-prj'
myAgent = 'ai-demo-mvp-chat-agent'
myVersion = '2'

try:
    project_client = AIProjectClient(endpoint=myEndpoint, credential=DefaultAzureCredential())
    openai_client = project_client.get_openai_client()
    response = openai_client.responses.create(
        input=[{'role': 'user', 'content': 'Tell me what you can help with.'}],
        extra_body={'agent_reference': {'type': 'agent_reference', 'name': myAgent, 'version': myVersion}},
    )
    print('OK')
    print(getattr(response, 'output_text', '<no output_text>'))
except Exception as error:
    print('ERR')
    print(type(error).__name__)
    print(str(error))
    traceback.print_exc()
