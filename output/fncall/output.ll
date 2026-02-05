; ModuleID = "main"
target triple = "x86_64-unknown-linux-gnu"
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

define void @"sayIt"()
{
entry:
  %".2" = bitcast [14 x i8]* @"str.-871984108823938901" to i8*
  call void @"display_string"(i8* %".2")
  call void @"newline"()
  ret void
}

@"fmt_space" = internal constant [2 x i8] c" \00"
@"str.-871984108823938901" = internal constant [14 x i8] c"Hello, world!\00"
define i32 @"main"()
{
entry:
  call void @"sayIt"()
  ret i32 0
}
