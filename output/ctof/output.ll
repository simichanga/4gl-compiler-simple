; ModuleID = "ctof"
target triple = "x86_64-unknown-linux-gnu"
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

declare void @"display_string"(i8* %".1")

declare void @"display_string_at"(i32 %".1", i32 %".2", i8* %".3")

declare void @"display_integer_at"(i32 %".1", i32 %".2", i32 %".3")

declare void @"display_float_at"(i32 %".1", i32 %".2", double %".3")

declare void @"newline"()

declare i32 @"read_integer"()

declare double @"read_float"()

declare void @"read_string"(i8* %".1", i32 %".2")

declare i32 @"string_length"(i8* %".1")

define i32 @"main"()
{
entry:
  %"centDeg" = alloca double
  store double              0x0, double* %"centDeg"
  %"fahrDeg" = alloca double
  store double              0x0, double* %"fahrDeg"
  %"keepOn" = alloca [1 x i8]
  store [1 x i8] c"\00", [1 x i8]* %"keepOn"
  %".5" = bitcast [2 x i8]* @"str.1207672388771614764" to i8*
  %".6" = bitcast [1 x i8]* %"keepOn" to i8*
  %".7" = call i8* @"strcpy"(i8* %".6", i8* %".5")
  %".8" = bitcast [37 x i8]* @"str.8750349519755000643" to i8*
  %".9" = bitcast [37 x i8]* @"str.8750349519755000643" to i8*
  call void @"display_string"(i8* %".9")
  call void @"newline"()
  br label %"while_cond"
while_cond:
  %".13" = bitcast [1 x i8]* %"keepOn" to i8*
  %".14" = bitcast [2 x i8]* @"str.1207672388771614764" to i8*
  %".15" = call i32 @"strcmp"(i8* %".13", i8* %".14")
  %".16" = icmp eq i32 %".15", 0
  %".17" = zext i1 %".16" to i32
  %".18" = icmp ne i32 %".17", 0
  br i1 %".18", label %"while_body", label %"while_exit"
while_body:
  %".20" = bitcast [18 x i8]* @"str.1374976191590225607" to i8*
  %".21" = bitcast [18 x i8]* @"str.1374976191590225607" to i8*
  call void @"display_string"(i8* %".21")
  %".23" = call double @"read_float"()
  store double %".23", double* %"centDeg"
  %".25" = load double, double* %"centDeg"
  %".26" = sitofp i32 9 to double
  %".27" = fmul double %".26", %".25"
  %".28" = sitofp i32 5 to double
  %".29" = fdiv double %".27", %".28"
  %".30" = sitofp i32 32 to double
  %".31" = fadd double %".29", %".30"
  store double %".31", double* %"fahrDeg"
  %".33" = bitcast [27 x i8]* @"str.765183678221531827" to i8*
  %".34" = bitcast [27 x i8]* @"str.765183678221531827" to i8*
  call void @"display_string"(i8* %".34")
  %".36" = bitcast [2 x i8]* @"fmt_space" to i8*
  call void @"display_string"(i8* %".36")
  %".38" = load double, double* %"fahrDeg"
  call void @"display_float"(double %".38")
  call void @"newline"()
  %".41" = bitcast [22 x i8]* @"str.1250522718850211062" to i8*
  %".42" = bitcast [22 x i8]* @"str.1250522718850211062" to i8*
  call void @"display_string"(i8* %".42")
  %".44" = bitcast [1 x i8]* %"keepOn" to i8*
  call void @"read_string"(i8* %".44", i32 2)
  br label %"while_cond"
while_exit:
  ret i32 0
}

@"str.1207672388771614764" = internal constant [2 x i8] c"y\00"
@"fmt_space" = internal constant [2 x i8] c" \00"
@"str.8750349519755000643" = internal constant [37 x i8] c"Centigrade-to-fahrenheit conversion.\00"
@"str.1374976191590225607" = internal constant [18 x i8] c"Centigrade temp: \00"
@"str.765183678221531827" = internal constant [27 x i8] c"old-fashioned equivalent: \00"
@"str.1250522718850211062" = internal constant [22 x i8] c"More of this (y/n) ? \00"