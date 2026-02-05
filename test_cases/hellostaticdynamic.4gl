DEFINE greeting CHAR(5)
DEFINE audience CHAR(5)

MAIN
    LET greeting = "Hello"
    LET audience = "world"
    CALL sayIt()
END MAIN

FUNCTION sayIt()
    DEFINE message CHAR(40)
    LET message = greeting
    DISPLAY message
END FUNCTION
