from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient
import traceback

endpoint = "https://ai-demo-mvp-foundry.services.ai.azure.com/api/projects/ai-demo-mvp-foundry-prj"
agent = "ai-demo-mvp-chat-agent"
version = "1"

try:
    project_client = AIProjectClient(endpoint=endpoint, credential=DefaultAzureCredential())
    openai_client = project_client.get_openai_client()
    response = openai_client.responses.create(
        input=[{"role": "user", "content": "hello"}],
        extra_body={"agent_reference": {"name": agent, "version": version}},
    )
    print("OK")
    print(getattr(response, "output_text", "<no output_text>"))
except Exception as error:
    print("ERR")
    print(type(error).__name__)
    print(str(error))
    traceback.print_exc()
