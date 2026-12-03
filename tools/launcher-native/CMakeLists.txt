# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
cmake_minimum_required(VERSION 3.20)
project(kofxi_launcher_native CXX)

# Prototype of the native launcher (ADR-0007): SDL2 + OpenGL 3.3, one self-contained executable.
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

include(FetchContent)
set(SDL_STATIC ON CACHE BOOL "" FORCE)
set(SDL_SHARED OFF CACHE BOOL "" FORCE)
set(SDL_TEST OFF CACHE BOOL "" FORCE)
FetchContent_Declare(SDL2 GIT_REPOSITORY https://github.com/libsdl-org/SDL.git GIT_TAG release-2.30.9 GIT_SHALLOW TRUE)
FetchContent_Declare(stb GIT_REPOSITORY https://github.com/nothings/stb.git GIT_TAG master GIT_SHALLOW TRUE)
FetchContent_MakeAvailable(SDL2 stb)

add_executable(launcher_native src/main.cpp)  # console subsystem while this is a prototype (prints FPS)
target_include_directories(launcher_native PRIVATE ${stb_SOURCE_DIR})
target_link_libraries(launcher_native PRIVATE SDL2::SDL2main SDL2::SDL2-static)
if(WIN32)
  target_link_libraries(launcher_native PRIVATE opengl32)
  if(MINGW)
    target_link_options(launcher_native PRIVATE -static -static-libgcc -static-libstdc++)
  endif()
endif()
