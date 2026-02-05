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

@"g_person" = global {i32, i32} {i32 0, i32 0}
define i32 @"main"()
{
entry:
  %"l_person" = alloca {i32, i32}
  store {i32, i32} {i32 0, i32 0}, {i32, i32}* %"l_person"
  %".3" = getelementptr {i32, i32}, {i32, i32}* %"l_person", i32 0, i32 0
  store i32 1, i32* %".3"
  %".5" = getelementptr {i32, i32}, {i32, i32}* %"l_person", i32 0, i32 1
  store i32 30, i32* %".5"
  %".7" = getelementptr {i32, i32}, {i32, i32}* %"l_person", i32 0, i32 0
  %".8" = load i32, i32* %".7"
  %".9" = getelementptr {i32, i32}, {i32, i32}* @"g_person", i32 0, i32 0
  store i32 %".8", i32* %".9"
  %".11" = getelementptr {i32, i32}, {i32, i32}* %"l_person", i32 0, i32 1
  %".12" = load i32, i32* %".11"
  %".13" = getelementptr {i32, i32}, {i32, i32}* @"g_person", i32 0, i32 1
  store i32 %".12", i32* %".13"
  %".15" = getelementptr {i32, i32}, {i32, i32}* %"l_person", i32 0, i32 0
  %".16" = load i32, i32* %".15"
  call void @"display_integer"(i32 %".16")
  %".18" = bitcast [2 x i8]* @"fmt_space" to i8*
  call void @"display_string"(i8* %".18")
  %".20" = getelementptr {i32, i32}, {i32, i32}* %"l_person", i32 0, i32 1
  %".21" = load i32, i32* %".20"
  call void @"display_integer"(i32 %".21")
  call void @"newline"()
  %".24" = getelementptr {i32, i32}, {i32, i32}* @"g_person", i32 0, i32 0
  %".25" = load i32, i32* %".24"
  call void @"display_integer"(i32 %".25")
  %".27" = bitcast [2 x i8]* @"fmt_space" to i8*
  call void @"display_string"(i8* %".27")
  %".29" = getelementptr {i32, i32}, {i32, i32}* @"g_person", i32 0, i32 1
  %".30" = load i32, i32* %".29"
  call void @"display_integer"(i32 %".30")
  call void @"newline"()
  ret i32 0
}

@"fmt_space" = internal constant [2 x i8] c" \00"