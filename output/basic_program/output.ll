; ModuleID = "main"
target triple = "x86_64-pc-windows-msvc"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-f80:128-n8:16:32:64-S128"

declare i32 @"printf"(i8* %".1", ...)

declare i8* @"malloc"(i64 %".1")

declare void @"free"(i8* %".1")

declare i8* @"strcpy"(i8* %".1", i8* %".2")

declare i8* @"memset"(i8* %".1", i32 %".2", i64 %".3")

declare i8* @"memcpy"(i8* %".1", i8* %".2", i64 %".3")

declare void @"display_integer"(i32 %".1")

declare void @"display_float"(double %".1")

declare void @"display_string"(i8* %".1")

declare void @"newline"()

declare i32 @"read_integer"()

declare double @"read_float"()

declare void @"read_string"(i8* %".1", i32 %".2")

define i32 @"add"(i32 %".1", i32 %".2")
{
entry:
  %"x" = alloca i32
  store i32 0, i32* %"x"
  store i32 %".1", i32* %"x"
  %"y" = alloca i32
  store i32 0, i32* %"y"
  store i32 %".2", i32* %"y"
  %"result" = alloca i32
  store i32 0, i32* %"result"
  %".9" = load i32, i32* %"x"
  %".10" = load i32, i32* %"y"
  %".11" = add i32 %".9", %".10"
  store i32 %".11", i32* %"result"
  %".13" = load i32, i32* %"result"
  ret i32 %".13"
}

define i32 @"main"()
{
entry:
  %"i" = alloca i32
  store i32 0, i32* %"i"
  %"j" = alloca i32
  store i32 0, i32* %"j"
  %"name" = alloca [20 x i8]
  store [20 x i8] c"\00\00\00\00\00\00\00\00\00\00\00\00\00\00\00\00\00\00\00\00", [20 x i8]* %"name"
  store i32 10, i32* %"i"
  store i32 5, i32* %"j"
  %".7" = trunc i32 4 to i8
  %".8" = getelementptr [20 x i8], [20 x i8]* %"name", i32 0, i32 0
  store i8 %".7", i8* %".8"
  %".10" = bitcast [17 x i8]* @"str.4683176444459145765" to i8*
  call void @"display_string"(i8* %".10")
  call void @"newline"()
  %".13" = bitcast [5 x i8]* @"str.6319386511640798711" to i8*
  call void @"display_string"(i8* %".13")
  %".15" = load i32, i32* %"i"
  call void @"display_integer"(i32 %".15")
  call void @"newline"()
  %".18" = load i32, i32* %"i"
  %".19" = load i32, i32* %"j"
  %".20" = icmp sgt i32 %".18", %".19"
  br i1 %".20", label %"then", label %"else"
then:
  %".22" = bitcast [13 x i8]* @"str.-6834711820987721140" to i8*
  call void @"display_string"(i8* %".22")
  call void @"newline"()
  %".25" = load i32, i32* %"i"
  %".26" = load i32, i32* %"j"
  %".27" = call i32 @"add"(i32 %".25", i32 %".26")
  store i32 %".27", i32* %"i"
  br label %"ifmerge"
else:
  %".30" = bitcast [22 x i8]* @"str.-1579002090805792450" to i8*
  call void @"display_string"(i8* %".30")
  call void @"newline"()
  br label %"ifmerge"
ifmerge:
  store i32 1, i32* %"i"
  br label %"for_cond"
for_cond:
  %".36" = load i32, i32* %"i"
  %".37" = icmp sle i32 %".36", 5
  br i1 %".37", label %"for_body", label %"for_exit"
for_body:
  %".39" = bitcast [17 x i8]* @"str.6377339370101866301" to i8*
  call void @"display_string"(i8* %".39")
  %".41" = load i32, i32* %"i"
  call void @"display_integer"(i32 %".41")
  call void @"newline"()
  br label %"for_inc"
for_inc:
  %".45" = load i32, i32* %"i"
  %".46" = add i32 %".45", 1
  store i32 %".46", i32* %"i"
  br label %"for_cond"
for_exit:
  br label %"while_cond"
while_cond:
  %".50" = load i32, i32* %"j"
  %".51" = icmp sgt i32 %".50", 0
  br i1 %".51", label %"while_body", label %"while_exit"
while_body:
  %".53" = load i32, i32* %"j"
  %".54" = sub i32 %".53", 1
  store i32 %".54", i32* %"j"
  %".56" = bitcast [12 x i8]* @"str.-1555811240629373845" to i8*
  call void @"display_string"(i8* %".56")
  %".58" = load i32, i32* %"j"
  call void @"display_integer"(i32 %".58")
  call void @"newline"()
  br label %"while_cond"
while_exit:
  %".62" = call i32 @"add"(i32 10, i32 20)
  ret i32 0
}

@"str.4683176444459145765" = internal constant [17 x i8] c"Starting program\00"
@"str.6319386511640798711" = internal constant [5 x i8] c"i = \00"
@"str.-6834711820987721140" = internal constant [13 x i8] c"i is greater\00"
@"str.-1579002090805792450" = internal constant [22 x i8] c"j is greater or equal\00"
@"str.6377339370101866301" = internal constant [17 x i8] c"Loop iteration: \00"
@"str.-1555811240629373845" = internal constant [12 x i8] c"Countdown: \00"