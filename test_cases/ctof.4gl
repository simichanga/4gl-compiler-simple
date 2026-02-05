MAIN
    DEFINE centDeg, fahrDeg DECIMAL(5,2)
    DEFINE keepOn CHAR(1)
    LET keepOn = "y"
    DISPLAY "Centigrade-to-fahrenheit conversion."
    WHILE keepOn == "y"
        PROMPT "Centigrade temp: " FOR centDeg
        LET fahrDeg = (9*centDeg)/5 + 32
        DISPLAY "old-fashioned equivalent: ", fahrDeg
        PROMPT "More of this (y/n) ? " FOR CHAR keepOn
    END WHILE
END MAIN
