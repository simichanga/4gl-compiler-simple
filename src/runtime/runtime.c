// src/runtime/runtime.c
#include "runtime.h"
#include <stdio.h>    // for printf
#include <stdlib.h>   // for malloc, free
#include <string.h>   // for strlen, strcpy, strcat

void display_integer(int value) {
    printf("%d", value);
    fflush(stdout);
}

void display_float(double value) {
    printf("%f", value);
    fflush(stdout);
}

void display_string(const char* value) {
    printf("%s", value);
    fflush(stdout);
}

void newline() {
    printf("\n");
    fflush(stdout);
}

// Positioned display implementations (simple terminal cursor move using ANSI)
void display_string_at(int row, int col, const char* value) {
    // Move cursor and print
    printf("\x1b[%d;%dH%s", row, col, value);
    fflush(stdout);
}

void display_integer_at(int row, int col, int value) {
    printf("\x1b[%d;%dH%d", row, col, value);
    fflush(stdout);
}

void display_float_at(int row, int col, double value) {
    printf("\x1b[%d;%dH%f", row, col, value);
    fflush(stdout);
}

// Input functions
int read_integer() {
    int v = 0;
    char buf[64];
    if (fgets(buf, sizeof(buf), stdin) == NULL) {
        return 0;
    }
    if (sscanf(buf, "%d", &v) != 1) {
        return 0;
    }
    return v;
}

double read_float() {
    double d = 0.0;
    char buf[128];
    if (fgets(buf, sizeof(buf), stdin) == NULL) {
        return 0.0;
    }
    if (sscanf(buf, "%lf", &d) != 1) {
        return 0.0;
    }
    return d;
}

void read_string(char* buf, int max_len) {
    if (!buf || max_len <= 0) return;
    fflush(stdout);

    // Use fgets to read a line and strip newline
    if (fgets(buf, max_len, stdin) == NULL) {
        buf[0] = '\0';
        return;
    }

    // If the newline was not read because the buffer was too small (e.g.
    // reading a single CHAR with max_len==2), consume the rest of the
    // line so subsequent reads don't see the leftover newline.
    size_t l = strlen(buf);
    if (l > 0 && buf[l-1] == '\n') {
        buf[l-1] = '\0';
    } else {
        int c;
        do {
            c = getchar();
        } while (c != EOF && c != '\n');
    }

    (void)buf; /* no-op to avoid unused variable warnings when debugging removed */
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