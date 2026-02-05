RECORD Person
  id INTEGER
  age INTEGER
END RECORD


DEFINE g_person Person

MAIN
  DEFINE l_person Person

  LET l_person.id = 1
  LET l_person.age = 30

  LET g_person.id = l_person.id
  LET g_person.age = l_person.age

  DISPLAY l_person.id, l_person.age
  DISPLAY g_person.id, g_person.age

END MAIN
