cmake_minimum_required(VERSION 3.18)
project(meddly_python VERSION 0.1.0 LANGUAGES CXX)

find_package(Python COMPONENTS Interpreter Development.Module REQUIRED)
find_package(pybind11 CONFIG REQUIRED)
include(CheckCXXSourceCompiles)

set(MEDDLY_ROOT "" CACHE PATH "Prefix of an independently installed MEDDLY")
find_path(MEDDLY_INCLUDE_DIR NAMES meddly/meddly.h
  HINTS "${MEDDLY_ROOT}/include" ENV MEDDLY_ROOT
  PATH_SUFFIXES include)
find_library(MEDDLY_LIBRARY NAMES meddly
  HINTS "${MEDDLY_ROOT}/lib" "${MEDDLY_ROOT}/lib64" ENV MEDDLY_ROOT
  PATH_SUFFIXES lib lib64)
if(NOT MEDDLY_INCLUDE_DIR OR NOT MEDDLY_LIBRARY)
  message(FATAL_ERROR "MEDDLY headers and shared library are required. Set MEDDLY_ROOT to the installation prefix, or set MEDDLY_INCLUDE_DIR and MEDDLY_LIBRARY.")
endif()
if(MEDDLY_LIBRARY MATCHES "\\.a$")
  message(FATAL_ERROR "A shared MEDDLY library is required, got ${MEDDLY_LIBRARY}")
endif()

pybind11_add_module(_native src/bindings.cpp)
# MEDDLY throws its non-std error type across the shared-library boundary.
# Hidden RTTI can prevent catches from matching on macOS.
set_target_properties(_native PROPERTIES CXX_VISIBILITY_PRESET default)
target_compile_features(_native PRIVATE cxx_std_17)
target_include_directories(_native PRIVATE "${MEDDLY_INCLUDE_DIR}")
target_link_libraries(_native PRIVATE "${MEDDLY_LIBRARY}")
# MEDDLY optionally exports GMP support. Check the library as well as the headers.
find_path(GMP_INCLUDE_DIR gmp.h)
find_library(GMP_LIBRARY NAMES gmp)
# Recheck when an existing build directory is pointed at a different MEDDLY.
unset(MEDDLY_HAS_GMP CACHE)
unset(MEDDLY_HAS_GMP)
if(GMP_INCLUDE_DIR AND GMP_LIBRARY)
  set(CMAKE_REQUIRED_INCLUDES "${MEDDLY_INCLUDE_DIR};${GMP_INCLUDE_DIR}")
  set(CMAKE_REQUIRED_LIBRARIES "${MEDDLY_LIBRARY};${GMP_LIBRARY}")
  set(CMAKE_REQUIRED_DEFINITIONS -DHAVE_LIBGMP)
  check_cxx_source_compiles("#include <meddly/meddly.h>\n#include <gmp.h>\nint main() { mpz_t n; mpz_init(n); MEDDLY::oper_item item(n); mpz_clear(n); }" MEDDLY_HAS_GMP)
  unset(CMAKE_REQUIRED_INCLUDES)
  unset(CMAKE_REQUIRED_LIBRARIES)
  unset(CMAKE_REQUIRED_DEFINITIONS)
endif()
if(MEDDLY_HAS_GMP)
  target_compile_definitions(_native PRIVATE HAVE_LIBGMP)
  target_include_directories(_native PRIVATE "${GMP_INCLUDE_DIR}")
  target_link_libraries(_native PRIVATE "${GMP_LIBRARY}")
endif()
get_filename_component(MEDDLY_LIBRARY_DIR "${MEDDLY_LIBRARY}" DIRECTORY)
set_target_properties(_native PROPERTIES INSTALL_RPATH "${MEDDLY_LIBRARY_DIR}")
install(TARGETS _native LIBRARY DESTINATION meddly RUNTIME DESTINATION meddly)
