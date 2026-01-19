// src/runtime/runtime.c
#include "runtime.h"
#include <stdio.h>    // for printf
#include <stdlib.h>   // for malloc, free
#include <string.h>   // for strlen, strcpy, strcat

void display_integer(int value) {
    printf("%d", value);
}

void display_float(double value) {
    printf("%f", value);
}

void display_string(const char* value) {
    printf("%s", value);
}

void newline() {
    printf("\n");
}

// Memory management
void* allocate_memory(int size) {
    return malloc(size);
}

void free_memory(void* ptr) {
    free(ptr);
}

// String utilities
int string_length(const char* str) {
    return strlen(str);
}

char* string_concat(const char* str1, const char* str2) {
    int len1 = strlen(str1);
    int len2 = strlen(str2);
    char* result = malloc(len1 + len2 + 1);
    strcpy(result, str1);
    strcat(result, str2);
    return result;
}