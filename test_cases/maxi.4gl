FUNCTION maxi(a,b)
#------------------------------
{  Calculate the maximum between two values  }

  DEFINE a  SMALLINT,
         b  CHAR(2),
         m  CHAR(2)

  IF a > b THEN
    LET m = a
  ELSE
    LET m = b
  END IF

  RETURN m
END FUNCTION
