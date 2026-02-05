// src/runtime/runtime.h
#ifndef RUNTIME_H
#define RUNTIME_H

#include <stdio.h>

// Function declarations
void display_integer(int value);
void display_float(double value);
void display_string(const char* value);
void newline();
// Positioned display variants
void display_string_at(int row, int col, const char* value);
void display_integer_at(int row, int col, int value);
void display_float_at(int row, int col, double value);
// Input routines
int read_integer();
double read_float();
void read_string(char* buf, int max_len);
void* allocate_memory(int size);
void free_memory(void* ptr);
int string_length(const char* str);
char* string_concat(const char* str1, const char* str2);

#endif