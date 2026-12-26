from abc import ABC, abstractmethod


from fastapi import FastAPI, Request, Response
from pydantic import BaseModel
# credits: https://stackoverflow.com/questions/78110125/how-to-dynamically-create-fastapi-routes-handlers-for-a-list-of-pydantic-models

class One(BaseModel):
    value: str


class Two(BaseModel):
    value: str


models = [One, Two]


def create_endpoint(m_name: str):
    async def endpoint(request: Request):
        print(request.url)
        return f"You called {m_name}"
    return endpoint

class Plugin(ABC):

    def __init__(self, model: BaseModel, namespace: str, methods: list[str]):
        self.__namespace = namespace
        self.__model = model
        self.__methods = methods

    def configure(self, app: FastAPI) -> None:
        app.add_api_route(f"/{self.__name__.lower()}", self.handle_request(self.__name__), methods=self.__methods)


    async def handle_request(self, request: Request, response: Response) -> Response:
        async def endpoint(r: Request):
            print(request.url)
            return f"You called {m_name}"

        return endpoint

        pass
