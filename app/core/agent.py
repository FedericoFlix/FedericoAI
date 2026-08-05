from app.domain.task import Task
from app.services.intent.intent_service import IntentService


class Agent:
    def __init__(self, router):
        self.router = router
        self.intent_service = IntentService()

    def process(self, message: str):
        intent = self.intent_service.analyze(message)

        if not intent["success"]:
            raise ValueError(intent["message"])

        task = Task(
            action=intent["action"],
            payload={
                "producto": intent["producto"],
                "cantidad": intent["cantidad"],
            },
        )

        return self.router.dispatch(task)
