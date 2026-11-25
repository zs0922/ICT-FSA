/* Ordered SA01 shadow writes only. Never START, ACK, poll or reset here. */
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <stdint.h>
#include <string.h>
#if !defined(__x86_64__) || __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error "This experimental helper supports little-endian x86_64 only"
#endif
static PyObject *write_shadow(PyObject *self, PyObject *args) {
    unsigned long long address;
    const char *bytes;
    Py_ssize_t size;
    if (!PyArg_ParseTuple(args, "Ky#", &address, &bytes, &size)) return NULL;
    if (!address || address % 4 || size != 104) {
        PyErr_SetString(PyExc_ValueError, "aligned mapped pointer and 104-byte descriptor required");
        return NULL;
    }
    volatile uint32_t *shadow = (volatile uint32_t *)(uintptr_t)address;
    for (int i = 0; i < 26; ++i) {
        if (PyErr_CheckSignals() < 0) return NULL;
        uint32_t word;
        memcpy(&word, bytes + 4*i, sizeof(word));
        shadow[i] = word;
        /* Device mapping and dependent volatile load preserve the protocol.
           Compiler barrier prevents host memory operations crossing the access. */
        __asm__ __volatile__("" ::: "memory");
        uint32_t readback = shadow[i];
        if (readback != word) {
            PyErr_Format(PyExc_RuntimeError, "descriptor shadow readback mismatch at word %d; START not issued", i);
            return NULL;
        }
    }
    if (PyErr_CheckSignals() < 0) return NULL;
    Py_RETURN_NONE;
}
static PyMethodDef methods[] = {
    {"write_shadow", write_shadow, METH_VARARGS, "Write and immediately read back each of 26 words."},
    {NULL, NULL, 0, NULL}
};
static struct PyModuleDef module = {PyModuleDef_HEAD_INIT, "_sa01_native", NULL, -1, methods, NULL, NULL, NULL, NULL};
PyMODINIT_FUNC PyInit__sa01_native(void) { return PyModule_Create(&module); }
