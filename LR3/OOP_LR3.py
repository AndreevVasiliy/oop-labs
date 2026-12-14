"""Лабораторная работа 3. Кодирование Person в JSON (ООП-стиль).

Проблема: объекты ссылаются друг на друга (p1 -> p2 -> p1), поэтому "в лоб"
json.dumps уйдёт в бесконечную рекурсию. Решение во всех способах одно:
сериализуем не дерево, а ГРАФ. Каждому человеку присваиваем номер, а в списке
друзей храним номера:

    {"root": 0, "persons": [{"name": ..., "born_in": ..., "friends": [1]}, ...]}

При восстановлении сначала создаём всех людей, и только потом расставляем связи.
pickle и marshal не используются.
"""
import datetime as dt
import json
import os
import tempfile
from typing import Any, Callable, Iterable, TypeVar

T = TypeVar("T")


def _collect(root: T, neighbours: Callable[[T], Iterable[T]]) -> list[T]:
    """Обход графа в глубину (итеративный, без рекурсии), root идёт первым.

    Каждый объект попадает в результат один раз - так обрываются циклы.
    """
    order: list[T] = []
    seen: set[int] = set()
    stack: list[T] = [root]
    while stack:
        item = stack.pop()
        if id(item) in seen:
            continue
        seen.add(id(item))
        order.append(item)
        stack.extend(neighbours(item))
    return order


class Person:
    def __init__(self, name: str, born_in: dt.datetime) -> None:
        self._name = name
        self._friends: list["Person"] = []
        self._born_in = born_in

    # Публичный интерфейс только для чтения. Он нужен способу №2:
    # без него нельзя закодировать объект, не нарушая инкапсуляцию.
    @property
    def name(self) -> str:
        return self._name

    @property
    def born_in(self) -> dt.datetime:
        return self._born_in

    @property
    def friends(self) -> tuple["Person", ...]:
        return tuple(self._friends)

    def add_friend(self, friend: "Person") -> None:
        self._friends.append(friend)
        friend._friends.append(self)

    # ------------------------------------------------------------------
    # Способ №3. Кодирование методами самого класса.
    #
    # Класс сам знает, как себя хранить, поэтому обращение к self._name /
    # other._friends формально не нарушает инкапсуляцию (код внутри класса).
    # Чем отличается от №1 и №2: внешний код не лезет в чужие поля и не
    # требует публичных геттеров. Проблемы: доменный класс начинает отвечать
    # ещё и за формат хранения (нарушение единственной ответственности);
    # добавить второй формат (XML, YAML) значит править Person; наследники
    # обязаны переопределять методы при добавлении новых полей; чтобы
    # восстановить объект, всё равно нужен обход через cls.__new__ либо
    # отдельный приватный конструктор.
    # ------------------------------------------------------------------
    def to_json(self) -> str:
        people = _collect(self, lambda p: p._friends)
        index = {id(p): i for i, p in enumerate(people)}
        payload = {"root": 0, "persons": [p._to_state(index) for p in people]}
        return json.dumps(payload, ensure_ascii=False, indent=2)

    def _to_state(self, index: dict[int, int]) -> dict[str, Any]:
        return {
            "name": self._name,
            "born_in": self._born_in.isoformat(),
            "friends": [index[id(f)] for f in self._friends],
        }

    @classmethod
    def from_json(cls, text: str) -> "Person":
        data = json.loads(text)
        states: list[dict[str, Any]] = data["persons"]
        people = [cls._from_state(state) for state in states]
        for person, state in zip(people, states):
            person._friends = [people[i] for i in state["friends"]]
        root: int = data["root"]
        return people[root]

    @classmethod
    def _from_state(cls, state: dict[str, Any]) -> "Person":
        person = cls.__new__(cls)  # без вызова __init__
        person._name = state["name"]
        person._born_in = dt.datetime.fromisoformat(state["born_in"])
        person._friends = []
        return person


# ----------------------------------------------------------------------
# Способ №1. Внешний кодек, НАРУШАЮЩИЙ инкапсуляцию.
#
# Читаем и пишем приватные поля (_name, _friends, _born_in) напрямую,
# объект создаём через Person.__new__, в обход конструктора.
# Плюсы: ничего не надо менять в Person; восстанавливается состояние
# один в один, включая дубликаты в списке друзей и их порядок, а также
# несимметричные связи.
# Минусы: кодек намертво привязан к именам приватных полей - переименовали
# поле в Person, и всё молча сломалось; инварианты конструктора и
# add_friend обходятся (можно создать объект в некорректном состоянии);
# это "хак", который линтеры и ревьюеры не любят.
# ----------------------------------------------------------------------
def encode_breaking(root: Person) -> str:
    people = _collect(root, lambda p: p._friends)
    index = {id(p): i for i, p in enumerate(people)}
    payload = {
        "root": 0,
        "persons": [
            {
                "name": p._name,
                "born_in": p._born_in.isoformat(),
                "friends": [index[id(f)] for f in p._friends],
            }
            for p in people
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def decode_breaking(text: str) -> Person:
    data = json.loads(text)
    states: list[dict[str, Any]] = data["persons"]
    people: list[Person] = []
    for state in states:
        person = Person.__new__(Person)
        person._name = state["name"]
        person._born_in = dt.datetime.fromisoformat(state["born_in"])
        person._friends = []
        people.append(person)
    for person, state in zip(people, states):
        person._friends = [people[i] for i in state["friends"]]
    root: int = data["root"]
    return people[root]


# ----------------------------------------------------------------------
# Способ №2. Внешний кодек, НЕ нарушающий инкапсуляцию.
#
# Используем только публичный интерфейс: свойства name / born_in / friends,
# конструктор Person(...) и метод add_friend.
# Плюсы: Person можно свободно рефакторить, пока публичный интерфейс
# стабилен; объекты создаются штатно, через конструктор, все инварианты
# соблюдены.
# Минусы: нужны публичные геттеры, которых могло не быть (расширяем API
# только ради сериализации); add_friend симметричен, поэтому при
# восстановлении мы вынуждены вызывать его один раз на пару и ПРЕДПОЛАГАТЬ,
# что граф симметричен; дубликаты друзей схлопываются, порядок списка
# друзей может измениться. Если у класса нет подходящего публичного API
# (например, нельзя задать друзей без симметрии), восстановить состояние
# вообще не получится.
# ----------------------------------------------------------------------
def encode_public(root: Person) -> str:
    people = _collect(root, lambda p: p.friends)
    index = {id(p): i for i, p in enumerate(people)}
    payload = {
        "root": 0,
        "persons": [
            {
                "name": p.name,
                "born_in": p.born_in.isoformat(),
                "friends": [index[id(f)] for f in p.friends],
            }
            for p in people
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def decode_public(text: str) -> Person:
    data = json.loads(text)
    states: list[dict[str, Any]] = data["persons"]
    people = [
        Person(state["name"], dt.datetime.fromisoformat(state["born_in"]))
        for state in states
    ]
    linked: set[tuple[int, int]] = set()
    for i, state in enumerate(states):
        for j in state["friends"]:
            pair = (min(i, j), max(i, j))
            if pair in linked:  # add_friend уже добавил связь в обе стороны
                continue
            linked.add(pair)
            people[i].add_friend(people[j])
    root: int = data["root"]
    return people[root]


# ---------------------------- работа с файлом ----------------------------

def save_text(path: str, text: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def load_text(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _check(restored: Person) -> None:
    assert restored.name == "Ivan"
    assert restored.born_in == dt.datetime(2020, 4, 12)
    assert len(restored.friends) == 1
    friend = restored.friends[0]
    assert friend.name == "Petr" and friend.born_in == dt.datetime(2021, 9, 27)
    assert friend.friends[0] is restored  # цикл восстановлен


if __name__ == "__main__":
    p1 = Person("Ivan", dt.datetime(2020, 4, 12))
    p2 = Person("Petr", dt.datetime(2021, 9, 27))
    p1.add_friend(p2)

    codecs: dict[str, tuple[Callable[[Person], str], Callable[[str], Person]]] = {
        "breaking": (encode_breaking, decode_breaking),
        "public": (encode_public, decode_public),
        "methods": (Person.to_json, Person.from_json),
    }
    with tempfile.TemporaryDirectory() as tmp:
        for title, (encode, decode) in codecs.items():
            path = os.path.join(tmp, f"{title}.json")
            save_text(path, encode(p1))          # объект -> строка -> файл
            _check(decode(load_text(path)))      # файл -> строка -> объект
            print(f"lab3 oop [{title}]: OK")

    # граф из трёх человек с несколькими циклами
    a = Person("A", dt.datetime(2000, 1, 1))
    b = Person("B", dt.datetime(2001, 2, 2))
    c = Person("C", dt.datetime(2002, 3, 3))
    a.add_friend(b)
    b.add_friend(c)
    c.add_friend(a)
    for encode, decode in codecs.values():
        r = decode(encode(a))
        assert sorted(f.name for f in r.friends) == ["B", "C"]
        by_name = {f.name: f for f in r.friends}
        assert r in by_name["B"].friends and r in by_name["C"].friends
        assert by_name["C"] in by_name["B"].friends  # B и C дружат между собой
    print("lab3 oop: цикл из трёх человек OK")
