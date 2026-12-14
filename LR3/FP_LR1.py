"""Лабораторная работа 3. Кодирование Person в JSON (функциональный стиль).

Человек - обычный словарь, а не класс:

    {"name": str, "born_in": datetime, "friends": list[<такие же словари>]}

Инкапсуляции здесь нет вообще: все поля открыты, поэтому проблемы "нарушать
или не нарушать" не существует - есть только проблема циклов.

Как и в ООП-версии, сериализуем граф: каждому человеку номер, в друзьях - номера.

Замечание о "чистоте". Идеально чистых функций тут не получится: цикл
p1 -> p2 -> p1 нельзя построить из неизменяемых данных без мутации, поэтому
add_friend и последний шаг decode_person (расстановка связей) изменяют словари.
Всё остальное - чистые функции без побочных эффектов.
"""
import datetime as dt
import json
import os
import tempfile
from typing import Any

PersonData = dict[str, Any]


def make_person(name: str, born_in: dt.datetime) -> PersonData:
    return {"name": name, "born_in": born_in, "friends": []}


def add_friend(person: PersonData, friend: PersonData) -> None:
    """Мутирует оба словаря (двусторонняя дружба), как add_friend в ООП-версии."""
    person["friends"].append(friend)
    friend["friends"].append(person)


def collect(root: PersonData) -> list[PersonData]:
    """Все достижимые люди, root первым. Итеративный обход, циклы обрываются по id."""
    order: list[PersonData] = []
    seen: set[int] = set()
    stack: list[PersonData] = [root]
    while stack:
        person = stack.pop()
        if id(person) in seen:
            continue
        seen.add(id(person))
        order.append(person)
        stack.extend(person["friends"])
    return order


def encode_person(root: PersonData) -> str:
    people = collect(root)
    index = {id(p): i for i, p in enumerate(people)}
    payload = {
        "root": 0,
        "persons": [
            {
                "name": p["name"],
                "born_in": p["born_in"].isoformat(),
                "friends": [index[id(f)] for f in p["friends"]],
            }
            for p in people
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def decode_person(text: str) -> PersonData:
    data = json.loads(text)
    states: list[dict[str, Any]] = data["persons"]
    # шаг 1: создаём всех людей без связей (чистое преобразование)
    people = [
        make_person(s["name"], dt.datetime.fromisoformat(s["born_in"]))
        for s in states
    ]
    # шаг 2: расставляем связи. Это единственная мутация: без неё циклический
    # граф не построить. Списки друзей заполняем как есть, без add_friend,
    # чтобы не терять дубликаты и несимметричные связи.
    for person, state in zip(people, states):
        person["friends"].extend(people[i] for i in state["friends"])
    root: int = data["root"]
    return people[root]


def save_text(path: str, text: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def load_text(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


# ----------------------------------------------------------------------
# Сравнение с ООП-способами (комментарий по заданию):
#
# * Нет проблемы инкапсуляции: данные открыты, кодек не "взламывает" объект,
#   конструктор обходить не надо - make_person просто возвращает словарь.
#   Это главный плюс ФП-версии: и точность восстановления (дубликаты,
#   порядок, несимметричные связи), и простота кода как у "нарушающего" ООП-
#   способа, но без ощущения хака.
# * Обратная сторона: никаких инвариантов. Любой код может записать в
#   "friends" что угодно или забыть сделать дружбу двусторонней, а тип
#   dict[str, Any] не защищает от опечаток в ключах. TypedDict немного
#   помогает статической проверке, но во время выполнения проверок нет.
# * Остаётся общая проблема всех способов: циклические ссылки требуют
#   сериализовать граф (номера вместо вложенных объектов) и двухфазное
#   восстановление, а даты нужно превращать в строки вручную.
# ----------------------------------------------------------------------

if __name__ == "__main__":
    p1 = make_person("Ivan", dt.datetime(2020, 4, 12))
    p2 = make_person("Petr", dt.datetime(2021, 9, 27))
    add_friend(p1, p2)

    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "person.json")
        save_text(path, encode_person(p1))
        restored = decode_person(load_text(path))

    assert restored["name"] == "Ivan"
    assert restored["born_in"] == dt.datetime(2020, 4, 12)
    friend = restored["friends"][0]
    assert friend["name"] == "Petr"
    assert friend["friends"][0] is restored  # цикл восстановлен
    print("lab3 functional: OK")
