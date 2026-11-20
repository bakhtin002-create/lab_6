#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
КВАНТ-6 — эмулятор учебной ЭВМ.  Лабораторная работа № 6.

Это ваш рабочий файл. Он уже запускается, но почти ничего не умеет:
в местах, помеченных  TODO, машину предстоит достроить вам.
Порядок работы — по главам задачника (lab6_student.html):

    глава 1  — Reader, load()                  -> python kvant.py info DEMO.kv6
    глава 2  — decode(), disassemble()         -> python kvant.py dis  DEMO.kv6
    глава 3  — wrap32, деление, стек, step()   -> python kvant.py run  DEMO.kv6 --no-limit
    глава 4  — CALL/RET, куча без сборки, PIX  -> экран вашего картриджа
    глава 5  — скрытые команды X1–X3           -> КОД-1
    глава 6  — сборщик мусора                  -> КОД-2 и послание
    глава 7  — (бонус) ускорение               -> python kvant.py bench BENCH.kv6

Проверка себя:   python test_kvant.py        (или  python test_kvant.py 3  — только глава 3)

Всё, что НЕ помечено TODO, — готовые инструменты: командная строка,
сохранение PNG, печать статистики. Их можно не трогать (но читать полезно).
"""

import hashlib
import os
import sys
import time
from dataclasses import dataclass, field
import matplotlib.pyplot as plt
# Чтобы русские буквы нормально печатались в консоли Windows.
try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass


# ════════════════════════════════════════════════════════════════════════
#  Ошибки
# ════════════════════════════════════════════════════════════════════════

class LoadError(Exception):
    """Файл не является исправным картриджем."""


class VMError(Exception):
    """Машина остановилась с ошибкой (деление на ноль, пустой стек и т. п.)."""


# ════════════════════════════════════════════════════════════════════════
#  ГЛАВА 1.  Загрузчик
# ════════════════════════════════════════════════════════════════════════

MAGIC = b'KVNT'


@dataclass
class Cartridge:
    """Всё, что загрузчик достал из файла."""
    owner: str                  # номер студенческого владельца
    kind: int                   # 0 — основной, 1 — бенчмарк, 2 — экзаменационный
    heap: int                   # ёмкость кучи в слотах
    nglobals: int               # сколько глобальных переменных G[...]
    entry: int                  # точка входа — адрес первой команды
    consts: list = field(default_factory=list)   # пул строк
    code: bytes = b''           # секция кода
    version: tuple = (1, 0)


class Reader:
    """Читает байты по порядку, как курсор в тексте.

    r = Reader(b'\\x00\\x2A\\xFF')
    r.u16()  -> 42      (два байта, старший вперёд)
    r.u8()   -> 255
    """

    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0            # где сейчас курсор

    def take(self, n: int) -> bytes:
        """Вернуть следующие n байтов и сдвинуть курсор. Если байтов не хватает — LoadError."""
        # TODO 1.1  Подсказка: срез  self.data[self.pos : self.pos + n]
        self.pos += n
        if self.pos > len(self.data):
            raise LoadError(f"Ошибка, не хватает байтов для обработки take({n}){len(self.data)},.")
        return self.data[self.pos-n:self.pos]


    def u8(self) -> int:
        """1 байт без знака (0…255)."""
        # TODO 1.1
        self.pos += 1
        if self.pos>len(self.data):
            raise LoadError("Ошибка. не хватает байтов для обработки u8 ")
        return int.from_bytes(self.data[self.pos-1:self.pos], "big")

    def u16(self) -> int:
        """2 байта без знака, big-endian."""
        # TODO 1.1  Подсказка: int.from_bytes(..., 'big')
        self.pos += 2
        if self.pos>len(self.data):
            raise LoadError("Ошибка. не хватает байтов для обработки u16 ")
        return int.from_bytes(self.data[self.pos-2:self.pos], "big")



    def u32(self) -> int:
        """4 байта без знака, big-endian."""
        # TODO 1.1
        self.pos += 4
        if self.pos>len(self.data):
            raise LoadError("Ошибка. не хватает байтов для обработки u8 ")
        return int.from_bytes(self.data[self.pos-4:self.pos], "big", signed=False)



def load(data: bytes) -> Cartridge:
    """Разобрать картридж (формат — в главе 1 задачника).

    Проверить: длину, сигнатуру KVNT, SHA-256 (последние 32 байта файла).
    При любой проблеме — raise LoadError('понятное сообщение').
    """
    # TODO 1.2  Порядок полей: сигнатура, версия, владелец, тип, куча,
    #           глобальные, точка входа, пул строк, код, контрольная сумма.
    c=Reader(data)
    #сичтывание сигнатуры KVNT
    sign=c.take(4).decode('utf-8')
    if sign!='KVNT':
        raise LoadError("Ошибка. не является картриджом KVNT.")
    #считывание версии
    c.u8()
    c.u8()
    #считывание имени владельца
    ln_name=c.u8()
    bname=c.take(ln_name)
    owner=bname.decode('utf-8')
    #считывание типа картриджа
    kind=c.u8()
    #считывание емкости кучи
    heap=c.u16()
    #считывание числа глобальных переменных
    nglobals=c.u8()
    #считывание точки ввода
    entry=c.u16()
    #считывание строк
    ammount=c.u16()
    consts=[]
    for i in range(ammount):
        ln=c.u16()
        bstr=c.take(ln)
        nstr=bstr.decode('utf-8')
        consts.append(nstr)
    #считывание кода
    ln_code=c.u32()
    code=c.take(ln_code)
    #считывание и проверка хеша
    len_all=c.pos

    sha_256 = c.take(32)
    c.pos=0
    test_256=hashlib.sha256(c.take(len(data)-32)).digest()

    if sha_256 != test_256:
        raise LoadError(f"Ошибка. несходство контрольной суммы.")

    else: return  Cartridge(owner=owner, kind=kind, heap=heap, nglobals=nglobals, entry=entry, consts=consts,code=code)


# ════════════════════════════════════════════════════════════════════════
#  ГЛАВА 2.  Команды и дизассемблер
# ════════════════════════════════════════════════════════════════════════

# Код операции -> (мнемоника, форма операндов).
# Буквы формы:  i — i32 (4 байта со знаком)   b — u8 (1 байт)
#               w — u16 (номер строки/теста)  a — u16 адрес перехода
# Например, CALL имеет форму 'ab': сначала адрес (2 байта), потом n (1 байт).
OPCODES = {
                                    #СТЕК--------------------------------
    0x00: ('NOP', ''),              #ничего
    0x01: ('PUSH', 'i'),            #Положить число v.
    0x02: ('POP', ''),              #Снять и выбросить.
    0x03: ('DUP', ''),              #Дублировать вершину.
    0x04: ('SWAP', ''),             #Поменять два верхних.
                                    #АРИФМЕТИКА-------------------------
    0x10: ('ADD', ''),              #плюс
    0x11: ('SUB', ''),              #минус
    0x12: ('MUL', ''),              #умножение
    0x13: ('DIV', ''),              #Округление к нулю. b = 0 — ошибка.
    0x14: ('MOD', ''),              #a − b·(a/b), знак делимого. b = 0 — ошибка.
    0x15: ('NEG', ''),              #умножение на минус
                                    #Сравнения---------------------------
    0x18: ('EQ', ''),               # (a = b)
    0x19: ('LT', ''),               # (a < b)
    0x1A: ('GT', ''),               # (a > b)
    0x1B: ('NOT', ''),              #(a = 0)
                                    #ПЕРЕМЕННЫЕ--------------------------
    0x20: ('LOAD', 'b'),            #… → … L[i]	Локальная текущего кадра; i > 15 — ошибка.
    0x21: ('STORE', 'b'),           #… v → …	L[i] = v.
    0x22: ('GLOAD', 'b'),           #… → … G[i]	Нет такой глобальной — ошибка.
    0x23: ('GSTORE', 'b'),          #… v → …	G[i] = v.
                                    #УПРАВЛЕНИЕ----------------------------
    0x28: ('JMP', 'a'),             #Перейти.
    0x29: ('JZ', 'a'),              #… v → …	Перейти, если v — число 0.
    0x2A: ('JNZ', 'a'),             #… v → …	Перейти, если v — не число 0.
    0x2B: ('CALL', 'ab'),           #… a₁ …aₙ → …	Вызов с n аргументами (глава 4).
    0x2C: ('RET', ''),              #… v → … v	Возврат значения (глава 4). В главной программе — ошибка.
    0x2D: ('HALT', ''),             #Нормальная остановка. завершение программы
                                    #КУЧА---------------------------------------
    0x30: ('NEW', ''),              #… n → … ref	Массив из n элементов (все — 0), 1 ≤ n ≤ 4096.
    0x31: ('GETF', ''),             #… ref i → … ref[i]	i вне 0…n−1 — ошибка.
    0x32: ('SETF', ''),             #… ref i v → …	ref[i] = v.
    0x33: ('LEN', ''),              #… ref → … n	Число элементов.
    0x34: ('MEMINFO', 'b'),         #… → … x	k = 0: число сборок; 1: занято слотов; 2: пик; 3: ёмкость.
                                    #Ввод-вывод и проверки-----------------------------
    0x38: ('PRINT', ''),            #… v → …	Вывести число в десятичной записи. убирается из стека
    0x39: ('PRINTC', ''),           #… v → …	Вывести символ с кодом Unicode v.  убирается из стека
    0x3A: ('PRINTS', 'w'),          #Вывести строку k из пула.
    0x3B: ('PIX', ''),              #… x y c → …	Пиксель (x, y) получает цвет c.
    0x3C: ('ASSERT', 'w'),          #… v → …	Если v — число 0: остановка «ASSERT k: тест не пройден».
                                    #ЧТО?------------------------------------------------
    0x40: ('X1', ''),               # a - b
    0x41: ('X2', ''),               #a ^ b xor
    0x42: ('X3', ''),               #a & b and
}

OPERAND_SIZE = {'i': 4, 'b': 1, 'w': 2, 'a': 2,'': 0}


def decode(code: bytes, pc: int):
    """Расшифровать одну команду по адресу pc.

    Вернуть кортеж (мнемоника, [операнды], адрес_следующей_команды)
    или None, если такого кода операции нет в OPCODES.

    decode(bytes([0x01, 0, 0, 0, 42]), 0)  ->  ('PUSH', [42], 5)
    decode(bytes([0x2B, 0, 8, 1]), 0)      ->  ('CALL', [8, 1], 4)
    """
    # TODO 2.1  Не забудьте: i32 — со знаком (int.from_bytes(..., 'big', signed=True)).
    c=Reader(code)
    c.pos=pc
    byte_comand=c.take(1)
    if OPCODES.get(int.from_bytes(byte_comand,'big',signed=True))==None:
        return None
    name_comand=OPCODES.get(int.from_bytes(byte_comand,'big',signed=True))[0]
    match OPCODES.get(int.from_bytes(byte_comand,'big',signed=True))[1]:
        case "":
            variants=[]
        case "a":
            variants=[c.u16()]
        case "b":
         variants=[c.u8()]
        case "w":
            variants=[c.u16()]
        case "i":
            variants=[int.from_bytes(c.take(4),"big", signed=True)]
        case "ab":
            variants=[c.u16(), c.u8()]
        case _:
            variants=[]
    ans=tuple([name_comand,variants,c.pos])
    return ans

def disassemble(cart: Cartridge) -> str:
    """Листинг всего кода в формате главы 2.

    L_0008:
      0008  LOAD    0
      0010  JZ      L_0019
      006C  PRINTS  0    ; 'ПРИВЕТ, КВАНТ-6!\\n'

    Метки L_XXXX — у адресов, на которые ведут переходы/вызовы, и у точки входа.
    Неизвестный байт печатается как  ??      0x40  и разбор идёт дальше со следующего байта.
    """
    # TODO 2.2  Сделайте два прохода: сначала соберите адреса меток, потом печатайте.
    code=cart.code
    c=Reader(code)
    pull=[("",[0],0)]
    tags=[]
    returns=0
    while c.pos<len(code):
        command=decode(code,c.pos)
        if command==None:
            pull.append(tuple(["??",[0x40], c.pos+1]))
        else:
            if command[0] in ["JMP", "JZ", "JNZ", "CALL"]:
                tags.append(command[1][0])
            if command[0] == "RET":
                returns+=1
            pull.append(command)
            c.pos=command[2]

    ans=""

    for i in range(1,len(pull)):
        num=pull[i-1][2]

        if num in tags or returns==0:
            ans+=f"L_{hex(num)[2:].zfill(4).upper()}:"
            if returns==0:
                ans+="    ; точка входа"
                returns=1
            ans+='\n'

        if pull[i][0] == "RET":
            returns-=1

        if pull[i][0] in ["JMP", "JZ", "JNZ", "CALL"]:
            if pull[i][0]=="CALL":
                tag=f"L_{hex(pull[i][1][0])[2:].zfill(4).upper()}, {pull[i][1][1]}"
            else:
                tag=f"L_{hex(pull[i][1][0])[2:].zfill(4).upper()}"
            form_num=f"  {hex(num)[2:].zfill(4).upper()}  {pull[i][0]:<8}{tag}\n"

        elif pull[i][0] == "PRINTS":
            form_num=f"  {hex(num)[2:].zfill(4).upper()}  {pull[i][0]:<8}{pull[i][1]}    ; "+repr(cart.consts[pull[i][1][0]])+'\n'
        else:
            form_num=f"  {hex(num)[2:].zfill(4).upper()}  {pull[i][0]:<8}{pull[i][1]}\n"
        ans+=form_num

    ans=ans.replace("[","")
    ans=ans.replace("]","")
    return ans


# ════════════════════════════════════════════════════════════════════════
#  ГЛАВА 3.  32-битная арифметика «как в Java»
# ════════════════════════════════════════════════════════════════════════

def wrap32(x: int) -> int:
    """Привести целое Python к 32-битному со знаком (отбросить старшие биты).

    wrap32(2**31) -> -2147483648      wrap32(65536 * 65536) -> 0
    """
    # TODO 3.1  Подсказка: x & 0xFFFFFFFF, а потом разберитесь со знаком.
    xb=x & 0xFFFFFFFF
    sb=bin(xb)[2:].zfill(32)

    if sb[0]=="1":
        xb-=2**32
    return xb


def java_div(a: int, b: int) -> int:
    """Частное, округлённое К НУЛЮ:  java_div(-7, 2) -> -3   (а -7 // 2 в Python = -4!)."""
    # TODO 3.2  b == 0 -> raise VMError('деление на ноль')
    if b==0:
        raise VMError('деление на ноль')
    az= a>=0
    bz= b>=0
    div=abs(a)//abs(b)
    if az != bz:
        div=-div
    return wrap32(div)



def java_mod(a: int, b: int) -> int:
    """Остаток со знаком делимого:  a - b * java_div(a, b).   java_mod(-7, 2) -> -1."""
    # TODO 3.2
    aw=wrap32(a)
    bw=wrap32(b)
    mod=aw-bw*java_div(a, b)
    return wrap32(mod)


# ════════════════════════════════════════════════════════════════════════
#  ГЛАВА 5.  Скрытые команды
# ════════════════════════════════════════════════════════════════════════
# Каждая скрытая команда — функция f(a, b) -> int, результат в 32 битах.
# Когда разгадаете команду, допишите её сюда, например:
#
#     def x1(a, b):
#         return wrap32(...)
#
#     HIDDEN = {'X1': x1}
#
# Пока команды нет в словаре, машина честно останавливается на ней
# с ошибкой «неизвестная команда 0x40».
def x1(a, b):
    return wrap32(abs(a - b))

def x2(a, b):
    return wrap32(a ^ b)

def x3(a, b):
    return wrap32(a & b)
# -------------------------------------------
HIDDEN = {"X1": x1, "X2": x2, "X3": x3}


# ════════════════════════════════════════════════════════════════════════
#  ГЛАВЫ 4 и 6.  Куча и сборщик мусора
# ════════════════════════════════════════════════════════════════════════

class HeapObject:
    """Массив в куче «Кванта». Ссылка на него — это сам объект Python."""
    __slots__ = ('items', 'alive', 'marked')

    def __init__(self, n: int, fill=0):
        self.items = [fill] * n     # элементы: числа или ссылки (HeapObject)
        self.alive = True           # False — объект освобождён сборщиком
        self.marked = False         # пометка для сборщика (глава 6)

    def __repr__(self):
        return f'<объект[{len(self.items)}]{"" if self.alive else " освобождён"}>'


class Heap:
    """Учёт памяти. Объект из n элементов занимает n + 1 слот."""

    def __init__(self, capacity: int, no_limit: bool = False):
        self.capacity = capacity
        self.no_limit = no_limit     # True — ёмкость игнорируется, сборки нет
        self.objects = []            # все созданные и ещё не освобождённые объекты
        self.used = 0                # занято слотов
        self.peak = 0                # максимум used за всё время
        self.gc_count = 0            # сколько раз запускалась сборка
        self.allocated = 0           # сколько объектов создано всего
        self.freed = 0               # сколько объектов освобождено всего
        self.log = []                # история для графика: (номер_команды, used, событие)

    def alloc(self, n: int, vm, fill=0) -> HeapObject:
        """Создать объект из n элементов (правила — глава 4, затем глава 6).

        vm передаётся, чтобы сборщик мог спросить у машины корни (vm.roots())
        и номер текущей команды (vm.steps) для графика.
        """
        # TODO 4.3  Проверить n (число, 1…4096), создать HeapObject, обновить
        #           used / peak / allocated, добавить в self.objects,
        #           записать в self.log (vm.steps, self.used, 'alloc').
        # TODO 6.3  Перед созданием: если не no_limit и used + (n+1) > capacity —
        #           self.collect(vm); если места всё равно нет — VMError('OUT OF MEMORY').
        if not self.no_limit:
            if self.used+n+1>vm.cap:
                self.collect(vm)
            if self.used + n + 1 > vm.cap:
                raise VMError("OUT OF MEMORY")
        self.log.append(tuple([vm.steps, self.used, "alloc"]))
        if 1<=n and n<=4096:
            self.objects.append(HeapObject(n, fill))
            self.used+=(n+1)
            self.peak=max(self.used, self.peak)
            self.allocated+=1
        else:
            raise VMError("Ошибка. индекс слишком большой")

    def collect(self, vm):
        """Сборка мусора «пометка и очистка» (mark & sweep). Глава 6."""
        # TODO 6.2  1) gc_count += 1, запись в log (vm.steps, used, 'gc_before')
        #           2) пометка: обойти всё достижимое из vm.roots()
        #              (без рекурсии Python — используйте список-«очередь дел»)
        #           3) очистка: непомеченные -> alive = False, вернуть их слоты,
        #              помеченным снять пометку
        #           4) запись в log (vm.steps, used, 'gc_after')
        if not self.no_limit:
            self.log.append(tuple([vm.steps, self.used, "gc_before"]))
            todo=[i for i in vm.roots() if type(i)==HeapObject]
            ln_past=0
            while ln_past!=len(todo):
                ln_past=len(todo)
                for i in todo:
                    if not i.marked:
                       for item in i.items:
                            if type(item)==HeapObject and item not in todo:
                                todo.append(item)
                    i.marked=True
            ans=[]
            self.gc_count += 1
            for i in self.objects:
                if i.marked==False:
                    i.alive = False
                    self.used=self.used-(len(i.items)+1)
                    self.freed+=1
                else:
                    ans.append(i)
            self.log.append(tuple([vm.steps, self.used, "gc_after"]))
            for i in ans:
                i.marked=False
            self.objects=ans

# ════════════════════════════════════════════════════════════════════════
#  ГЛАВЫ 3–6.  Машина
# ════════════════════════════════════════════════════════════════════════

STACK_LIMIT = 1024
FRAME_LIMIT = 256
NLOCALS = 16


class Frame:
    """Кадр вызова функции."""
    __slots__ = ('locals', 'ret', 'base')

    def __init__(self, ret: int, base: int):
        self.locals = [0] * NLOCALS   # L[0] … L[15]
        self.ret = ret                # адрес возврата
        self.base = base              # «дно»: высота стека в момент входа


class VM:
    def __init__(self, cart: Cartridge, hidden=None, heap_capacity=None,
                 no_limit=False, echo=False, trace=False):
        self.cart = cart
        self.code = cart.code
        self.pc = cart.entry
        self.stack = []                           # стек операндов
        self.frames = [Frame(ret=-1, base=0)]     # кадр главной программы
        self.globals = [0] * cart.nglobals
        self.cap = cart.heap if heap_capacity is None else heap_capacity
        self.heap = Heap(self.cap, no_limit)
        self.screen = [[0] * 32 for _ in range(32)]   # screen[y][x]
        self.out = []                             # всё, что напечатала программа
        self.steps = 0
        self.halted = False
        self.echo = echo                          # печатать вывод сразу
        self.trace = trace                        # печатать каждую команду (отладка)
        self.hidden = HIDDEN if hidden is None else hidden
        self.handlers = self._build_handlers()



    # ── готовые инструменты ─────────────────────────────────────────────
    def _build_handlers(self):
        """Таблица диспетчеризации: мнемоника -> метод op_<мнемоника>.

        Метод op_push обрабатывает PUSH, op_add — ADD и т. д. Если метода нет,
        команда считается неизвестной. Скрытые команды берутся из self.hidden.
        """
        table = {}
        for name, _form in OPCODES.values():
            method = getattr(self, 'op_' + name.lower(), None)
            if name in ('X1', 'X2', 'X3'):
                if name in self.hidden:
                    table[name] = self._make_hidden(self.hidden[name])
            elif method is not None:
                table[name] = method
            else:
                table[name] = self._not_yet(name)
        return table

    @staticmethod
    def _not_yet(name):
        def handler(args):
            raise NotImplementedError(f'команда {name} — нет метода op_{name.lower()}')
        return handler

    def _make_hidden(self, f):
        def handler(args):
            b = self.pop_int()
            a = self.pop_int()
            self.push(wrap32(f(a, b)))
        return handler

    def write(self, text: str):
        """Вывод программы (PRINT, PRINTC, PRINTS)."""
        self.out.append(text)
        if self.echo:
            print(text, end='', flush=True)

    def output(self) -> str:
        return ''.join(self.out)

    @property
    def frame(self) -> Frame:
        """Текущий кадр."""
        return self.frames[-1]

    def run(self, max_steps=200_000_000):
        while not self.halted:
            if self.steps >= max_steps:
                raise VMError('слишком много шагов — похоже на бесконечный цикл')
            if self.trace:
                print(self.trace_line(), file=sys.stderr)
            self.step()

    def trace_line(self) -> str:
        d = decode(self.code, self.pc)
        what = '??' if d is None else (d[0] + ' ' + ', '.join(map(str, d[1]))).strip()
        top = ', '.join(_short(v) for v in self.stack[-6:])
        return f'{self.steps:>8}  {self.pc:04X}  {what:<18} стек: [{"…, " if len(self.stack) > 6 else ""}{top}]'

    def stats(self) -> str:
        h = self.heap
        return ('=== СТАТИСТИКА ===\n'
                f'команд выполнено:     {self.steps}\n'
                f'сборок мусора:        {h.gc_count}\n'
                f'пик / ёмкость кучи:   {h.peak} / {h.capacity}\n'
                f'занято в конце:       {h.used}\n'
                f'объектов создано:     {h.allocated}\n'
                f'объектов освобождено: {h.freed}\n')

    # ── ГЛАВА 3: стек ───────────────────────────────────────────────────
    def push(self, v):
        """Положить значение на стек. Больше STACK_LIMIT — VMError('переполнение стека')."""
        # TODO 3.3
        if len(self.stack)>STACK_LIMIT:
            raise VMError(f'переполнение стека')
        if type(v) is int:
            self.stack.append(wrap32(v))
        if type(v) is HeapObject:
            self.stack.append(v)

    def pop(self):
        """Снять значение. Если стек не выше дна текущего кадра — VMError('стек пуст')."""
        # TODO 3.3  Дно — self.frame.base
        if len(self.stack)==self.frame.base:
            raise VMError('стек пуст')
        else:
            self.stack.pop()


    def pop_int(self) -> int:
        """Снять ЧИСЛО. Если там ссылка — VMError('ожидалось число')."""
        # TODO 3.3
        x=self.stack.pop()
        if type(x) is int:
            return x
        else:
            raise VMError('ожидалось число')


    def pop_ref(self) -> HeapObject:
        """Снять ССЫЛКУ на живой объект. Число — 'ожидалась ссылка';
        освобождённый объект — 'обращение к освобождённому объекту'."""
        # TODO 4.3
        x=self.stack.pop()
        if type(x) is HeapObject:
            if x.alive:
                return x
            else:
                raise VMError("Ошибка. обращение к освобожденному объекту. ")
        else:
            raise VMError('ожидалась ссылка')

    # ── ГЛАВА 3: главный цикл ───────────────────────────────────────────
    def step(self):
        """Выполнить одну команду: выборка -> расшифровка -> исполнение.

        1. Взять pc; расшифровать команду decode(self.code, pc).
           Нет такой команды (None) или для неё нет обработчика в self.handlers —
           VMError(f'pc={pc:04X}: неизвестная команда 0x{байт:02X}').
        2. self.steps += 1;  self.pc = адрес следующей команды
           (переходы потом сами перепишут self.pc).
        3. Вызвать обработчик: self.handlers[мнемоника](операнды).
        4. Если обработчик бросил VMError(msg), перебросить
           VMError(f'pc={pc:04X} {мнемоника}: {msg}') — чтобы было видно, где упало.
        """
        # TODO 3.4
        c = Reader(self.code)
        command=decode(self.code, self.pc)
        c.pc=self.pc
        if command is None:
            raise VMError(f'pc={self.pc:04X}: неизвестная команда 0x{hex(c.take(1)[0]).upper()[2:]}')
        elif command[0] not in self.handlers.keys():
            raise VMError(f'pc={self.pc:04X}: неизвестная команда 0x{hex(c.take(1)[0]).upper()[2:]}')
        else:
            self.steps += 1
            self.pc = command[2]
            try:
                self.handlers[command[0]](command[1])
            except VMError as e:
                raise VMError(f'pc={c.pc:04X} {command[0]}: {e} {self.stack}')

    # ── обработчики команд ──────────────────────────────────────────────
    # Каждый получает список операндов args (может быть пустым).
    # Три уже написаны — по ним видно, как устроены остальные.

    def op_nop(self, args):
        pass

    def op_push(self, args):
        self.push(args[0])

    def op_prints(self, args):
        self.write(self.cart.consts[args[0]])

    def op_halt(self, args):
        self.halted = True

    # TODO 3.5  Напишите остальные обработчики. Имена: op_pop, op_dup, op_swap,
    #   op_add, op_sub, op_mul, op_div, op_mod, op_neg, op_eq, op_lt, op_gt, op_not,
    #   op_load, op_store, op_gload, op_gstore, op_jmp, op_jz, op_jnz,
    #   op_print, op_printc, op_assert                                  (глава 3)
    #   op_call, op_ret, op_new, op_getf, op_setf, op_len, op_meminfo, op_pix (глава 4)
    #
    # Пример для разгона:
    #
    #   def op_add(self, args):
    #       b = self.pop_int()          # вершина — второй операнд!
    #       a = self.pop_int()
    #       self.push(wrap32(a + b))
    def _binary(self,funct):
        b=self.pop_int()
        a=self.pop_int()
        ans = wrap32(funct(a,b))
        self.push(ans)

    def op_pop(self,arg):
        self.pop()

    def op_dup(self,arg):
        a=self.stack[-1]
        self.push(a)

    def op_swap(self,arg):
        b = self.pop_obj()
        a = self.pop_obj()
        self.push(b)
        self.push(a)
#Арифметика--------------------------------------------------------------------
    def op_add(self,arg):
        self._binary(lambda a, b: a+b)

    def op_sub(self,arg):
        self._binary(lambda a, b: a-b)

    def op_mul(self,arg):
        self._binary(lambda a, b: a*b)

    def op_div(self,arg):
        self._binary(lambda a, b: java_div(a,b))

    def op_mod(self,arg):
        self._binary(lambda a, b: java_mod(a,b))

    def op_neg(self,arg):
        a=self.pop_int()
        a=-a
        self.push(a)
#Сравниения---------------------------------------------------------
    def op_eq(self,arg):
        a=self.pop_obj()
        b=self.pop_obj()
        if type(a) != type(b):
            self.push(0)
        elif type(a)==int:
            self.push(int(a==b))
        else:
            self.push(int(a is b))

    def op_lt(self,arg):
        self._binary(lambda a, b: int(a<b))

    def op_gt(self,arg):
        self._binary(lambda a, b: int(a>b))

    def op_not(self,arg):
        a=self.stack[-1]
        self.pop()
        self.push(int(a==0))
#Переменные----------------------------------------------------------
    def op_load(self,arg):
        i=arg[0]
        try:
            self.push(self.frames[-1].locals[i])
        except IndexError:
            raise VMError(f"Ошибка. не найдена локальная текущего кадра по {i}")

    def op_store(self,arg):
        i = arg[0]
        try:
            self.frames[-1].locals[i]=self.stack[-1]
            self.op_pop([])
        except IndexError:
            raise VMError(f"Ошибка. не найдена локальная текущего кадра по {i}")

    def op_gload(self,arg):
        i=arg[0]
        try:
            self.push(self.globals[i])
        except IndexError:
            raise VMError(f"Ошибка. не найдена глобальная под адресом {i}")

    def op_gstore(self,arg):
        i=arg[0]
        try:
            self.globals[i]=self.stack[-1]
            self.op_pop([])
        except IndexError:
            raise VMError(f"Ошибка. не найдена глобальная под адресом {i}")
#управление----------------------------------------------------------------
    def op_jmp(self,i):
        self.pc=i[0]

    def op_jz(self,i):
        num=self.stack[-1]
        self.pop()
        if type(num) == int:
            if num == 0:
                self.pc=i[0]

    def op_jnz(self,i):
        num=self.stack[-1]
        self.pop()
        if type(num) == int:
            if num!=0:
                self.pc=i[0]
        else:
            self.pc=i[0]

#Ввод и вывод проверки--------------------------------------------------------
    def op_print(self,arg):
        i=self.pop_int()
        self.write(str(i))

    def op_printc(self,arg):
        i=self.pop_int()
        ans=chr(i)
        self.write(ans)

    def op_assert(self, arg):
        i=self.pop_int()
        if i==0:
            raise VMError(f"ASSERT {arg[0]}: тест не пройден")
#4 глава----------------------------------------------------------------------------
    def pop_obj(self):
        x=self.stack[-1]
        self.pop()
        if type(x)==HeapObject:
            if not x.alive:
                raise VMError("Ошибка. обращение к освобожденному объекту. ")
        return x

    def op_call(self, arg):
        if len(self.frames)==10000:
            raise VMError("ошибка глубины рекурсии")
        self.frames.append(Frame(self.pc, 0))
        arguments=[ self.pop_obj() for i in range(arg[1])]
        arguments.reverse()
        for i in range(len(arguments)):
            self.frames[-1].locals[i]=arguments[i]
        self.frames[-1].base=len(self.stack)
        self.pc=arg[0]

    def op_ret(self, arg):
        if len(self.frames)==1:
            raise VMError("RET из главной")
        v=self.stack[-1]
        self.pop()
        while len(self.stack)>self.frames[-1].base:
            self.pop()
        self.push(v)
        self.pc=self.frames[-1].ret
        self.frames.pop()

    def op_new(self, arg):
        n=self.pop_int()
        self.heap.alloc(n, self, fill=0)
        self.push(self.heap.objects[-1])

    def op_getf(self, arg):
        i=self.pop_int()
        ref=self.pop_ref()
        try:
            x=ref.items[i]
            self.push(x)
        except IndexError:
            raise VMError("Ошибка, индекс слишком большой для массива")

    def op_setf(self, arg):
        v=self.stack[-1]
        self.pop()
        i=self.pop_int()
        ref=self.pop_ref()
        ref.items[i]=v

    def op_len(self, arg):
        ref=self.pop_ref()
        self.push(len(ref.items))

    def op_meminfo(self, arg):
        i=arg[0]
        match i:
            case 0:
                self.push(self.heap.gc_count)
            case 1:
                self.push(self.heap.used)
            case 2:
                self.push(self.heap.peak)
            case 3:
                self.push(self.cap)

    def op_pix(self, arg):
        c=self.pop_int()
        y=self.pop_int()
        x=self.pop_int()
        try:
            self.screen[y][x]=c
        except IndexError:
            raise VMError("Координаты за пределами экрана")




    # ── ГЛАВА 6: корни ──────────────────────────────────────────────────
    def roots(self):
        """Все значения, с которых сборщик начинает обход:
        стек операндов, локальные ВСЕХ кадров, глобальные."""
        # TODO 6.1  Удобно сделать генератором:  yield from self.stack  и т. д.
        yield from self.stack
        for i in self.frames:
            yield from i.locals
        yield from self.globals

def _short(v):
    return f'obj[{len(v.items)}]' if isinstance(v, HeapObject) else str(v)


# ════════════════════════════════════════════════════════════════════════
#  Готовые инструменты: экран, график, командная строка
# ════════════════════════════════════════════════════════════════════════

PALETTE = [(0x00, 0x00, 0x00), (0x3b, 0x5b, 0xdb), (0xc2, 0x3b, 0x22), (0x8f, 0x3f, 0xa0),
           (0x2f, 0x9e, 0x44), (0x23, 0xa6, 0xc9), (0xe8, 0xc5, 0x47), (0xf2, 0xf2, 0xee)]


def save_png(screen, path, scale=10):
    """Сохранить экран 32×32 в PNG без сторонних библиотек (zlib + struct)."""
    import struct
    import zlib
    w = h = 32 * scale
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        row = screen[y // scale]
        for x in range(w):
            raw.extend(PALETTE[row[x // scale]])

    def chunk(tag, data):
        c = struct.pack('>I', len(data)) + tag + data
        return c + struct.pack('>I', zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(bytes(raw), 9)) + chunk(b'IEND', b''))
    with open(path, 'wb') as f:
        f.write(png)


def plot_heap(log, capacity, path):
    """График занятости кучи (глава 6). По горизонтали — номер команды, по вертикали — used."""
    # TODO 6.4  matplotlib: точки из log, линия ёмкости (axhline), моменты сборок.
    steps=[i[0] for i in log]
    used=[i[1] for i in log]
    plt.plot(steps, used)
    plt.xlabel("Номер команды")
    plt.ylabel("общая емкость")
    plt.axhline(y=capacity, color='r', label="максимальная допустимая емкость")
    plt.title("График емкости в зависимости от номера команды")
    plt.legend()
    plt.savefig(path)


BENCH_EXPECTED = 'БЕНЧМАРК: КОЛЛАЦ, N = 5000\nЛУЧШЕЕ n = 3711, ДЛИНА = 237\nСУММА ДЛИН = 387940\n'


def calibrate(n=1_500_000):
    """Эталонная нагрузка «как у интерпретатора»: стек, словарь, вызовы методов.
    Нужна, чтобы сравнивать скорость машин на разных ноутбуках (глава 7). Не меняйте её."""
    stack = []
    push, pop = stack.append, stack.pop
    table = {0: lambda a, b: a + b, 1: lambda a, b: a ^ b}
    x = 1
    t0 = time.perf_counter()
    for i in range(n):
        push(i)
        push(x)
        b = pop()
        a = pop()
        x = table[i & 1](a, b) & 0xFFFF
    return n / (time.perf_counter() - t0)


def read_cartridge(path):
    with open(path, 'rb') as f:
        return load(f.read())


def cmd_info(path):
    with open(path, 'rb') as f:
        data = f.read()
    c = load(data)
    kinds = {0: 'основной', 1: 'бенчмарк', 2: 'экзаменационный'}
    print(f'Файл:           {path} ({len(data)} байт)')
    print(f'Версия формата: {c.version[0]}.{c.version[1]}')
    print(f'Владелец:       {c.owner}')
    print(f'Тип:            {c.kind} ({kinds.get(c.kind, "?")})')
    print(f'Ёмкость кучи:   {c.heap} слотов')
    print(f'Глобальных:     {c.nglobals}')
    print(f'Точка входа:    0x{c.entry:04X}')
    print(f'Длина кода:     {len(c.code)} байт')
    print(f'SHA-256:        совпадает')
    print(f'Пул строк ({len(c.consts)}):')
    for i, s in enumerate(c.consts):
        print(f'  {i:>3}: {s!r}')


def cmd_dis(path, out=None):
    text = disassemble(read_cartridge(path))
    if out:
        with open(out, 'w', encoding='utf-8') as f:
            f.write(text)
        print(f'Листинг записан в {out}')
    else:
        print(text, end='')


def cmd_run(path, no_limit=False, heap=None, out_dir='out', trace=False):
    cart = read_cartridge(path)
    vm = VM(cart, heap_capacity=heap, no_limit=no_limit, echo=True, trace=trace)
    t0 = time.perf_counter()
    try:
        vm.run()
    except VMError as e:
        print(f'\nОШИБКА VM: {e}')
    dt = time.perf_counter() - t0
    print()
    print(vm.stats(), end='')
    print(f'время:                {dt:.2f} с')
    os.makedirs(out_dir, exist_ok=True)
    png = os.path.join(out_dir, f'screen_{cart.owner}.png')
    save_png(vm.screen, png)
    print(f'Экран сохранён: {png}')
    if vm.heap.log and not no_limit:
        plot_heap(vm.heap.log, vm.heap.capacity, os.path.join(out_dir, f'heap_{cart.owner}.png'))
    return vm


def cmd_bench(path, profile=False):
    cart = read_cartridge(path)
    vm = VM(cart)
    print('Бенчмарк запущен, подождите…', flush=True)
    t0 = time.perf_counter()
    if profile:
        import cProfile
        import pstats
        prof = cProfile.Profile()
        prof.enable()
    try:
        vm.run()
    except VMError as e:
        print(f'ОШИБКА VM: {e}')
        return
    dt = time.perf_counter() - t0
    if profile:
        prof.disable()
        pstats.Stats(prof).sort_stats('tottime').print_stats(12)
    print(vm.output(), end='')
    ok = vm.output() == BENCH_EXPECTED
    speed = vm.steps / dt
    calib = calibrate()
    index = speed / calib * 1000
    print(f'\nкоманд: {vm.steps:,}   время: {dt:.2f} с   скорость: {speed:,.0f} команд/с'.replace(',', ' '))
    print(f'ответ верный: {"ДА" if ok else "НЕТ — результат не засчитывается"}')
    print(f'КВАНТ-ИНДЕКС: {index:.0f}' if ok else 'КВАНТ-ИНДЕКС: —')
    print(f'(Python {sys.version.split()[0]}; калибровка {calib:,.0f} оп/с)'.replace(',', ' '))


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(prog='kvant.py', description='Эмулятор ЭВМ «Квант-6»')
    sub = p.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('info', help='заголовок и пул строк')
    s.add_argument('file')
    s = sub.add_parser('dis', help='дизассемблер')
    s.add_argument('file')
    s.add_argument('-o', '--out')
    s = sub.add_parser('run', help='запустить картридж')
    s.add_argument('file')
    s.add_argument('--no-limit', action='store_true', help='без ограничения кучи и без сборки')
    s.add_argument('--heap', type=int, help='заменить ёмкость кучи')
    s.add_argument('--out', default='out', help='папка для PNG')
    s.add_argument('--trace', action='store_true', help='печатать каждую команду (в stderr)')
    s = sub.add_parser('bench', help='замер скорости (глава 7)')
    s.add_argument('file')
    s.add_argument('--profile', action='store_true', help='показать, где тратится время')
    a = p.parse_args(argv)
    try:
        if a.cmd == 'info':
            cmd_info(a.file)
        elif a.cmd == 'dis':
            cmd_dis(a.file, a.out)
        elif a.cmd == 'run':
            cmd_run(a.file, a.no_limit, a.heap, a.out, a.trace)
        elif a.cmd == 'bench':
            cmd_bench(a.file, a.profile)
    except LoadError as e:
        print(f'Картридж не загружен: {e}')
        sys.exit(1)
    except FileNotFoundError as e:
        print(f'Нет такого файла: {e.filename}')
        sys.exit(1)
    except NotImplementedError as e:
        print(f'\nЭта часть машины ещё не построена: {e}.\n'
              f'Найдите в kvant.py соответствующий TODO.')
        sys.exit(2)


if __name__ == '__main__':
    main()
