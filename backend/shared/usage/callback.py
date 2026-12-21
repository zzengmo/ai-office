"""Record each actual LangChain chat-model callback in the common usage format."""
from langchain_core.callbacks import BaseCallbackHandler
from backend.shared.contracts import UsageRecord
from backend.shared.usage import estimate_cost_usd


class CallUsage(BaseCallbackHandler):
    def __init__(self):
        self.records = []
        self._models = {}
        self.default_model = None

    def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
        params = kwargs.get("invocation_params") or {}
        metadata = kwargs.get("metadata") or {}
        self._models[run_id] = (params.get("model") or params.get("model_name")
                                or metadata.get("ls_model_name") or self.default_model)

    def on_llm_end(self, response, *, run_id, **kwargs):
        model_id = self._models.pop(run_id, None)
        if not model_id:
            return
        usage = {}
        for generation in response.generations:
            for item in generation:
                message = getattr(item, "message", None)
                if getattr(message, "usage_metadata", None):
                    usage = message.usage_metadata
                    break
            if usage:
                break
        input_tokens = usage.get("input_tokens")
        output_tokens = usage.get("output_tokens")
        self.records.append(UsageRecord(
            model_id=model_id, status="completed",
            input_tokens=input_tokens, output_tokens=output_tokens,
            estimated_cost_usd=estimate_cost_usd(model_id, input_tokens, output_tokens),
        ))

    def on_llm_error(self, error, *, run_id, **kwargs):
        model_id = self._models.pop(run_id, None)
        if model_id:
            self.records.append(UsageRecord(model_id=model_id, status="failed"))
