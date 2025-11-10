FUNCTION add(x INTEGER, y INTEGER)
    DEFINE result INTEGER
    LET result = x + y
    RETURN result
END FUNCTION

MAIN
    DEFINE i INTEGER
    DEFINE j INTEGER
    DEFINE name CHAR(20)

    LET i = 10
    LET j = 5
    LET name = "Test"

    DISPLAY "Starting program"
    DISPLAY "i = ", i

    IF i > j THEN
        DISPLAY "i is greater"
        LET i = add(i, j)
    ELSE
        DISPLAY "j is greater or equal"
    END IF

    FOR i = 1 TO 5
        DISPLAY "Loop iteration: ", i
    END FOR

    WHILE j > 0
        LET j = j - 1
        DISPLAY "Countdown: ", j
    END WHILE

    CALL add(10, 20)
END MAIN
