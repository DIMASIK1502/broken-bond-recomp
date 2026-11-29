Naruto: The Broken Bond (PC / ReXGlue)
======================================

Launch: Launcher.exe (or Start.bat / Запуск.bat).

Build Launcher.exe (Visual Studio needed):

    build_launcher.bat

Place Launcher.exe next to broken_bond.exe, the ReXGlue DLLs (rexruntime*,
rexgpu-host*, rexgpu-xenos*, TracyClient*) and a game\ folder with your
extracted Xbox 360 dump.

Renderer (Graphics tab):
  Native Vulkan — the main one: draws the game's own Direct3D calls with
                  Vulkan, works on integrated graphics too. Needs Vulkan 1.2.
  Xenos         — ReXGlue's Xbox 360 GPU emulation on D3D12, the fallback if
                  something draws wrong. ROV is always on (NVIDIA needs it).

Presets (native renderer):
  Performance — 720p, no MSAA (integrated graphics, weak PCs)
  Medium      — 720p or 1080p, MSAA 2x
  Quality     — the monitor's resolution, MSAA 4x

Custom settings live on the Graphics and Controls tabs. 60 FPS interpolation
is experimental.

Saves:  Documents\broken_bond\
Logs:   logs\run.log
F9 in-game writes the next frame to logs\ (attach it to a rendering bug report).
On Xenos, do not press F4 "Save to config" in-game.
Do not rename the game\ folder.
