@echo off
setlocal
call "D:\Visual Studio\2022\Common7\Tools\VsDevCmd.bat" -arch=x64 -host_arch=x64 -vcvars_ver=14.44
if errorlevel 1 exit /b %errorlevel%
set "PATH=D:\Visual Studio\2022\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin;D:\Visual Studio\2022\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja;%PATH%"
cmake -S "D:\aseprite" -B "%~dp0build-aseprite" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_LINKER="D:/Visual Studio/2022/VC/Tools/MSVC/14.44.35207/bin/Hostx64/x64/link.exe" -DLAF_BACKEND=skia -DSKIA_DIR="%~dp0deps/skia-m124" -DSKIA_LIBRARY_DIR="%~dp0deps/skia-m124/out/Release-x64" -DSKIA_LIBRARY="%~dp0deps/skia-m124/out/Release-x64/skia.lib"
if errorlevel 1 exit /b %errorlevel%
cmake --build "%~dp0build-aseprite" --target aseprite --parallel 6
exit /b %errorlevel%
