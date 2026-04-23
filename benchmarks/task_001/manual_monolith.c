#include <stdio.h>

#define TEMPLE_MONOLITH 1

// MODULE_FILE: include/app.h
#ifndef APP_H
#define APP_H

int add_pair(int left, int right);
int multiply_pair(int left, int right);

#endif

// MODULE_FILE: src/app.c
#ifndef TEMPLE_MONOLITH
#include "../include/app.h"
#endif

int add_pair(int left, int right) {
    return left + right;
}

int multiply_pair(int left, int right) {
    return left * right;
}

// MODULE_FILE: src/main.c
#ifndef TEMPLE_MONOLITH
#include <stdio.h>
#include "../include/app.h"
#endif

int main(void) {
    printf("%d %d\n", add_pair(2, 3), multiply_pair(3, 3));
    return 0;
}
