from concurrent.futures import ThreadPoolExecutor
from azure.identity import AzureCliCredential, ChainedTokenCredential, DefaultAzureCredential
from azure.ai.projects import AIProjectClient
import os

os.environ.setdefault('OPENAI_API_VERSION', '2024-10-21')
endpoint = 'https://ai-demo-mvp-foundry.services.ai.azure.com/api/projects/ai-demo-mvp-foundry-prj'
agent = 'ai-demo-mvp-chat-agent'
version = '2'

def call_foundry():
    credential = ChainedTokenCredential(AzureCliCredential(), DefaultAzureCredential())
    project_client = AIProjectClient(endpoint=endpoint, credential=credential)
    openai_client = project_client.get_openai_client()
    response = openai_client.responses.create(
        input=[{'role': 'user', 'content': 'hello from thread'}],
        extra_body={'agent_reference': {'type': 'agent_reference', 'name': agent, 'version': version}},
    )
    return getattr(response, 'output_text', '<no output_text>')

with ThreadPoolExecutor(max_workers=1) as executor:
    future = executor.submit(call_foundry)
    print('THREAD_RESULT')
    print(future.result())
