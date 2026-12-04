from random import randint
data = bytearray(open('DEMO.kv6', 'rb').read())
data[randint(0,len(data))] ^= 1                      # «перевернуть» младший бит одного байта
open('broken.kv6', 'wb').write(data)

g = (x for x in range(5))
print(2 in g)
print(3 in g)
print(4 in g)