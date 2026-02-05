; ModuleID = "main"
target triple = "x86_64-pc-windows-msvc"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-f80:128-n8:16:32:64-S128"

declare i32 @"printf"(i8* %".1", ...)

declare i8* @"malloc"(i64 %".1")

declare void @"free"(i8* %".1")

declare i8* @"strcpy"(i8* %".1", i8* %".2")

declare i8* @"memset"(i8* %".1", i32 %".2", i64 %".3")

declare i8* @"memcpy"(i8* %".1", i8* %".2", i64 %".3")

declare i32 @"strcmp"(i8* %".1", i8* %".2")

declare void @"display_integer"(i32 %".1")

declare void @"display_float"(double %".1")

define void @"display_string"(i8* %".1")
{
entry:
  %".3" = bitcast [3 x i8]* @"fmt_str" to i8*
  %".4" = call i32 (i8*, ...) @"printf"(i8* %".3", i8* %".1")
  ret void
}

declare void @"display_string_at"(i32 %".1", i32 %".2", i8* %".3")

declare void @"display_integer_at"(i32 %".1", i32 %".2", i32 %".3")

declare void @"display_float_at"(i32 %".1", i32 %".2", double %".3")

define void @"newline"()
{
entry:
  %".2" = bitcast [2 x i8]* @"fmt_newline" to i8*
  %".3" = call i32 (i8*, ...) @"printf"(i8* %".2")
  ret void
}

declare i32 @"read_integer"()

declare double @"read_float"()

declare void @"read_string"(i8* %".1", i32 %".2")

declare i32 @"string_length"(i8* %".1")

define void @"a"()
{
entry:
  store i32 1, i32* @"x"
  ret void
}

@"x" = global i32 0
@"fmt_str" = internal constant [3 x i8] c"%s\00"
@"fmt_newline" = internal constant [2 x i8] c"\0a\00"