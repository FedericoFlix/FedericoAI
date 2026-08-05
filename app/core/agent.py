from app.domain.enums import TaskAction
from app.domain.task import Task


class Agent:
    def __init__(self, router):
        self.router = router

    def process(self, message: str):
        task = self.interpret(message)

        return self.router.dispatch(task)

    def interpret(self, message: str):
        text = message.lower()

        if "cotizar" in text or "cotización" in text:
            return Task(
                action=TaskAction.COTIZAR,
                payload={
                    "producto": "Caño PVC 110mm",
                    "cantidad": 20,
                },
            )

        raise ValueError("No pude interpretar la solicitud")
