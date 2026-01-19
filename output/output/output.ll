; ModuleID = "main"
target triple = "x86_64-unknown-linux-gnu"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-f80:128-n8:16:32:64-S128"

declare i32 @"printf"(i8* %".1", ...)

declare i8* @"malloc"(i64 %".1")

declare void @"free"(i8* %".1")

declare void @"display_integer"(i32 %".1")

declare void @"display_float"(double %".1")

declare void @"display_string"(i8* %".1")

declare void @"newline"()

define i32 @"main"()
{
entry:
  %".2" = bitcast [12 x i8]* @"str.-7948196250832004212" to i8*
  call void @"display_string"(i8* %".2")
  call void @"newline"()
  ret i32 0
}

@"str.-7948196250832004212" = internal constant [12 x i8] c"Hello World\00"