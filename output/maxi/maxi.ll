; ModuleID = "main"
target triple = "x86_64-unknown-linux-gnu"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-f80:128-n8:16:32:64-S128"

declare i32 @"printf"(i8* %".1", ...)

declare i8* @"malloc"(i64 %".1")

declare void @"free"(i8* %".1")

declare i8* @"strcpy"(i8* %".1", i8* %".2")

declare void @"display_integer"(i32 %".1")

declare void @"display_float"(double %".1")

declare void @"display_string"(i8* %".1")

declare void @"newline"()

define i8* @"maxi"(i16 %".1", i8* %".2")
{
entry:
  %"a" = alloca i16
  store i16 0, i16* %"a"
  store i16 %".1", i16* %"a"
  %"b" = alloca i8*
  store i8* %".2", i8** %"b"
  %"m" = alloca [2 x i8]
  store [2 x i8] c"\00\00", [2 x i8]* %"m"
  %".8" = load i16, i16* %"a"
  %".9" = load i8*, i8** %"b"
  %".10" = load i8, i8* %".9"
  %".11" = zext i8 %".10" to i32
  %".12" = zext i16 %".8" to i32
  %".13" = icmp sgt i32 %".12", %".11"
  br i1 %".13", label %"then", label %"else"
then:
  %".15" = load i16, i16* %"a"
  %".16" = trunc i16 %".15" to i8
  %".17" = getelementptr [2 x i8], [2 x i8]* %"m", i32 0, i32 0
  store i8 %".16", i8* %".17"
  br label %"ifmerge"
else:
  %".20" = load i8*, i8** %"b"
  %".21" = bitcast [2 x i8]* %"m" to i8*
  %".22" = call i8* @"strcpy"(i8* %".21", i8* %".20")
  br label %"ifmerge"
ifmerge:
  %".24" = bitcast [2 x i8]* %"m" to i8*
  %".25" = add i64 2, 1
  %".26" = call i8* @"malloc"(i64 %".25")
  %".27" = call i8* @"strcpy"(i8* %".26", i8* %".24")
  ret i8* %".26"
}
