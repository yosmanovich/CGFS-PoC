from azure.identity import AzureCliCredential, ChainedTokenCredential, DefaultAzureCredential
from azure.ai.projects import AIProjectClient
import os
import traceback

os.environ.setdefault('OPENAI_API_VERSION', '2024-10-21')

endpoint = 'https://ai-demo-mvp-foundry.services.ai.azure.com/api/projects/ai-demo-mvp-foundry-prj'
agent = 'ai-demo-mvp-chat-agent'
version = '2'

try:
    credential = ChainedTokenCredential(AzureCliCredential(), DefaultAzureCredential())
    project_client = AIProjectClient(endpoint=endpoint, credential=credential)
    openai_client = project_client.get_openai_client()
    response = openai_client.responses.create(
        input=[{'role': 'user', 'content': 'hello'}],
        extra_body={'agent_reference': {'type': 'agent_reference', 'name': agent, 'version': version}},
    )
    print('OK')
    print(getattr(response, 'output_text', '<no output_text>'))
except Exception as error:
    print('ERR')
    print(type(error).__name__)
    print(str(error))
    traceback.print_exc()
