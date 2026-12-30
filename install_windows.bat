@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
echo ============================================================
echo   Code-Driven MV Skills v1.0 - Windows 一键安装器
echo   包含: retro-game-pixel-mv / 小克像素mv / 赛璐璐视频skill
echo ============================================================
echo.
echo 请选择要安装的目标 AI 客户端:
echo   [1] Antigravity 全局技能目录 (%USERPROFILE%\.gemini\config\skills)
echo   [2] Antigravity 整包插件目录 (%USERPROFILE%\.gemini\config\plugins\code-mv-skills)
echo   [3] Claude Code 全局技能目录 (%USERPROFILE%\.claude\skills)
echo   [4] Codex / Cursor 通用目录  (%USERPROFILE%\.agents\skills)
echo.
set /p CHOICE="请输入编号 [1-4] (默认 1): "
if "%CHOICE%"=="" set CHOICE=1

set "SCRIPT_DIR=%~dp0"
if "%CHOICE%"=="1" set "TARGET=%USERPROFILE%\.gemini\config\skills"
if "%CHOICE%"=="2" set "TARGET=%USERPROFILE%\.gemini\config\plugins\code-mv-skills"
if "%CHOICE%"=="3" set "TARGET=%USERPROFILE%\.claude\skills"
if "%CHOICE%"=="4" set "TARGET=%USERPROFILE%\.agents\skills"

if not defined TARGET (
    echo 无效选项，已退出。
    pause
    exit /b 1
)

echo.
echo [1/3] 正在复制到: %TARGET%
if "%CHOICE%"=="2" (
    if not exist "%TARGET%" mkdir "%TARGET%"
    xcopy /E /I /Y /Q "%SCRIPT_DIR%skills" "%TARGET%\skills" >nul
    xcopy /E /I /Y /Q "%SCRIPT_DIR%rules" "%TARGET%\rules" >nul
    copy /Y "%SCRIPT_DIR%plugin.json" "%TARGET%\plugin.json" >nul
) else (
    if not exist "%TARGET%" mkdir "%TARGET%"
    xcopy /E /I /Y /Q "%SCRIPT_DIR%skills\retro-game-pixel-mv" "%TARGET%\retro-game-pixel-mv" >nul
    xcopy /E /I /Y /Q "%SCRIPT_DIR%skills\小克像素mv" "%TARGET%\小克像素mv" >nul
    xcopy /E /I /Y /Q "%SCRIPT_DIR%skills\赛璐璐视频skill" "%TARGET%\赛璐璐视频skill" >nul
)
echo       Skill 文件安装完成!

echo.
echo [2/3] 环境体检 (Python & FFmpeg)...
where python >nul 2>nul && (echo       [OK] Python 已就绪) || (echo       [WARN] 未检测到 Python 3，请先安装 Python 3.9+)
where ffmpeg >nul 2>nul && (echo       [OK] FFmpeg 已就绪) || (echo       [WARN] 未检测到 FFmpeg，请运行 winget install Gyan.FFmpeg)

echo.
set /p INST_PIP="[3/3] 是否现在安装 Python 依赖 (requirements.txt)? [y/N]: "
if /I "%INST_PIP%"=="y" (
    python -m pip install -r "%SCRIPT_DIR%requirements.txt"
)

echo.
echo ============================================================
echo   安装完成! 重启或刷新客户端后即可用斜杠或自然语言触发:
echo   /retro-game-pixel-mv   /小克像素mv   /赛璐璐视频skill
echo ============================================================
pause
