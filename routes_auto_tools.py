"""Auto-generated tool metadata for the /auto router.

Consolidated from 78 routes_auto_*.py files by scripts/_consolidate_auto.py.
Split out of routes_auto.py for maintainability — this is pure data (no code).
"""

TOOLS = {
  "aider": {
    "added": "2026-08-16",
    "command": "aider --yes --no-git --message \"<prompt>\"",
    "desc": "aider is AI pair programming in your terminal. It edits code in a local git repo using LLMs (OpenAI, Anthropic, DeepSeek, local models). Can run headlessly with --yes --message for fully automated code edits.",
    "exe": "aider",
    "install": {
      "pip": "pip install aider-install",
      "pipx": "pipx install aider-install",
      "uv": "uv tool install aider-install"
    },
    "repo": "Aider-AI/aider",
    "stars": 48267,
    "url": "https://github.com/Aider-AI/aider"
  },
  "apktool": {
    "added": "2026-06-30",
    "desc": "APK reverse engineering tool \u2014 decode resources to nearly original form, rebuild after modification",
    "exe": "apktool",
    "repo": "iBotPeaches/Apktool",
    "stars": 21000,
    "url": "https://github.com/iBotPeaches/Apktool"
  },
  "autohotkey": {
    "added": "2026-07-06",
    "command": "AutoHotkey64.exe / AutoHotkey32.exe",
    "desc": "AutoHotkey - macro-creation and automation-oriented scripting utility for Windows \u2014 run AHK scripts, compile, send keys, and control automation via AutoHotkey CLI",
    "exe": "ahk2exe",
    "repo": "AutoHotkey/AutoHotkey",
    "stars": 12693,
    "url": "https://github.com/AutoHotkey/AutoHotkey"
  },
  "bat": {
    "added": "2026-08-08",
    "candidates": [
      "C:\\Program Files\\bat\\bat.exe",
      "C:\\Program Files (x86)\\bat\\bat.exe"
    ],
    "command": "bat [OPTIONS] [FILE]",
    "desc": "bat is a cat clone with syntax highlighting, line numbers, Git integration, and paging. Supports hundreds of languages and ships with themes.",
    "exe": "bat",
    "install": {
      "choco": "choco install bat",
      "scoop": "scoop install bat",
      "winget": "winget install sharkdp.bat"
    },
    "repo": "sharkdp/bat",
    "stars": 60141,
    "url": "https://github.com/sharkdp/bat"
  },
  "bitsadmin": {
    "added": "2026-07-18",
    "command": "bitsadmin /<operation> [args]",
    "desc": "Built-in Windows BITS (Background Intelligent Transfer Service) administration \u2014 create and manage background download/upload jobs, list all jobs with status/progress, monitor transfer activity, suspend/resume/cancel/complete jobs, add files to jobs, set job priority, manage BITS cache and peer caching",
    "exe": "bitsadmin.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/bitsadmin"
  },
  "certutil": {
    "added": "2026-07-10",
    "command": "certutil <hashfile|-encode|-decode|-store|-cat|-viewstore|-dump|-verifystore|-repairstore>",
    "desc": "Built-in Windows Certificate Services utility \u2014 compute file hashes (MD5/SHA1/SHA256), encode/decode Base64, manage certificates and CRLs, dump certificate stores, generate certificate templates",
    "exe": "certutil.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/certutil"
  },
  "chkdsk": {
    "added": "2026-07-19",
    "command": "chkdsk <volume:> [/F] [/R] [/X]",
    "desc": "Built-in Windows Check Disk \u2014 verify file system integrity, repair disk errors, discover bad sectors, perform offline scans, manage scheduled scans for next boot",
    "exe": "chkdsk.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/chkdsk"
  },
  "choco": {
    "added": "2026-07-11",
    "command": "choco <install|search|upgrade|uninstall|list|info|pin|outdated>",
    "desc": "Chocolatey package manager for Windows \u2014 search, install, upgrade, uninstall, list, pin, and manage software packages from the command line and automate software management",
    "exe": "choco.exe",
    "repo": "chocolatey/choco",
    "stars": 11446,
    "url": "https://github.com/chocolatey/choco"
  },
  "cognee": {
    "added": "2026-06-30",
    "command": "cognee-cli recall",
    "desc": "Definitive data management for AI agents: memory, knowledge graphs, and RAG pipelines",
    "exe": "cognee-cli.exe",
    "repo": "topoteretes/cognee",
    "stars": 1800,
    "url": "https://github.com/topoteretes/cognee"
  },
  "copyq": {
    "added": "2026-07-05",
    "command": "copyq <subcommand>",
    "desc": "Clipboard manager with advanced features \u2014 manage clipboard history, copy/paste text, search, and scripting via copyq CLI",
    "exe": "copyq.exe",
    "repo": "hluk/CopyQ",
    "stars": 11956,
    "url": "https://github.com/hluk/CopyQ"
  },
  "defrag": {
    "added": "2026-07-21",
    "command": "defrag <volume> [/A | /D | /O | /L | /G | /B | /X | /K | /T] [/U] [/V] [/H] [/M]",
    "desc": "Built-in Windows disk optimization \u2014 analyze fragmentation, defrag HDDs, rettrim SSDs, tier optimize, boot optimize, consolidate free space, track progress, multi-volume parallel operation",
    "exe": "Defrag.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/defrag"
  },
  "delta": {
    "added": "2026-08-11",
    "command": "delta [--version] [--list-languages] [--list-themes] [file.diff]",
    "desc": "delta is a syntax-highlighting pager for git, diff, grep, and blame output. It formats diffs with side-by-side or line-by-line views, line numbers, syntax highlighting, and theme support. Use it to make code review output beautiful and readable.",
    "endpoints": {
      "/auto/delta/format": "POST \u2014 syntax-highlight a diff or text snippet",
      "/auto/delta/info": "Feature metadata, install status, version",
      "/auto/delta/languages": "GET \u2014 list supported languages for highlighting",
      "/auto/delta/ping": "Health check",
      "/auto/delta/themes": "GET \u2014 list available color themes"
    },
    "exe": "delta",
    "install": {
      "scoop": "scoop install delta",
      "winget": "winget install dandavison.delta"
    },
    "repo": "dandavison/delta",
    "stars": 31711,
    "url": "https://github.com/dandavison/delta"
  },
  "detect_it_easy": {
    "added": "2026-08-13",
    "command": "diec.exe [-j] [-d] [-u] [-r] [-i] <file-or-directory>",
    "desc": "Detect It Easy (DiE) is a powerful file type identification tool popular among malware analysts and reverse engineers. It identifies file format, compiler, packer/protector, and linker via combined signature + heuristic analysis. The console build 'diec' (batch mode) emits machine-readable JSON (-j), XML (-x), CSV (-c) or plain text. Use it to fingerprint binaries before deeper analysis.",
    "endpoints": {
      "/auto/detect_it_easy/detect": "POST \u2014 fingerprint a file or directory (json, deep, heuristic, recursive, info)",
      "/auto/detect_it_easy/info": "Feature metadata, install status, version",
      "/auto/detect_it_easy/ping": "Health check"
    },
    "exe": "detect_it_easy",
    "install": {
      "scoop": "scoop install detect-it-easy",
      "winget": "winget install horsicq.DIE-engine"
    },
    "repo": "horsicq/Detect-It-Easy",
    "stars": 11337,
    "url": "https://github.com/horsicq/Detect-It-Easy"
  },
  "difftastic": {
    "added": "2026-08-21",
    "command": "difft [--display {inline|side-by-side|json}] [--language <lang>] [--exit-code] <file1> <file2>",
    "desc": "Difftastic (difft) is a structural diff tool that understands syntax - it compares files by their parsed AST rather than raw lines, so renamed/reordered code blocks align correctly and output highlights whole syntactic units (strings, comments, function calls) instead of noisy line diffs. Emits ANSI-color output or machine-readable JSON (--display json) - ideal for code-review and self-improvement pipelines.",
    "endpoints": {
      "/auto/difftastic/diff": "POST - structural diff of two files or two inline strings (inline/side-by-side/json)",
      "/auto/difftastic/languages": "GET - list supported languages with their file extensions",
      "/auto/difftastic/info": "Feature metadata, install status, version",
      "/auto/difftastic/ping": "Health check"
    },
    "exe": "difft",
    "install": {
      "choco": "choco install difftastic",
      "scoop": "scoop install difftastic",
      "winget": "winget install Wilfred.difftastic"
    },
    "repo": "Wilfred/difftastic",
    "stars": 25805,
    "url": "https://github.com/Wilfred/difftastic"
  },
  "devika": {
    "added": "2026-06-30",
    "desc": "Agentic AI software engineer \u2014 understands human instructions, researches, codes, and builds software projects",
    "exe": "devika",
    "repo": "stitionai/devika",
    "stars": 19000,
    "url": "https://github.com/stitionai/devika"
  },
  "devtoys": {
    "added": "2026-07-22",
    "command": "DevToys.CLI.exe [tool] [options]",
    "desc": "A Swiss Army knife for developers. Bundle of tiny tools (base64, hash, JSON format, regex, lorem ipsum, etc.) for quick dev tasks.",
    "exe": "powershell.exe",
    "repo": "DevToys-app/DevToys",
    "stars": 31789,
    "tools": [
      "base64-encode",
      "base64-decode",
      "hash",
      "json-format",
      "html-encode",
      "html-decode",
      "url-encode",
      "url-decode",
      "jwt-decode",
      "uuid-generate",
      "lorem-ipsum",
      "regex"
    ],
    "url": "https://github.com/DevToys-app/DevToys"
  },
  "diskpart": {
    "added": "2026-07-19",
    "command": "diskpart /s <script>",
    "desc": "Built-in Windows Disk Partition Manager \u2014 list/create/delete/format partitions, assign drive letters, manage volumes, convert disk types (MBR/GPT), manage VHDs, clean disks, set active partitions",
    "exe": "diskpart.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/diskpart"
  },
  "dism": {
    "added": "2026-07-09",
    "command": "dism /online /<operation>",
    "desc": "Built-in Windows Deployment Imaging Service and Management \u2014 query/restore component health, manage Windows features and packages, scan/restore system image, manage CBS logs, enable/disable optional features",
    "exe": "Dism.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/dism-reference"
  },
  "doggo": {
    "added": "2026-08-19",
    "command": "doggo [flags] [TYPE ...] <domain> [@resolver]",
    "desc": "doggo is a modern, human-friendly command-line DNS client written in Go \u2014 a dig replacement with colorful tabular output and first-class JSON. Resolve A/AAAA/MX/TXT/CNAME/NS/SOA records, query a specific resolver with @server (UDP, TCP, or DoH/DoT/DoQ via https:// URLs), reverse lookups with --reverse, and machine-readable --json for scripting.",
    "exe": "doggo",
    "install": {
      "scoop": "scoop install doggo",
      "winget": "winget install doggo",
      "go": "go install github.com/mr-karan/doggo/cmd/doggo@latest"
    },
    "repo": "mr-karan/doggo",
    "stars": 4429,
    "url": "https://github.com/mr-karan/doggo"
  },
  "driverquery": {
    "added": "2026-07-21",
    "command": "driverquery [/FO TABLE|LIST|CSV] [/NH] [/SI] [/V] [/S system]",
    "desc": "Built-in Windows driver listing \u2014 enumerate all installed device/system drivers, display as TABLE/LIST/CSV, show signed driver info, verbose module details, query remote systems",
    "exe": "driverquery.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/driverquery"
  },
  "duf": {
    "added": "2026-08-20",
    "command": "duf --json [--all] [--only-fs <fs>] [--hide-fs <fs>] [--sort <col>]",
    "desc": "duf is a cross-platform 'df' alternative with a clean, colorized table and a machine-readable --json mode. It lists every mounted filesystem with device, mount point, filesystem type, total/used/free bytes and inode counts in one call \u2014 ideal for disk-space monitoring and low-space alerting from CoAgent.",
    "exe": "duf",
    "install": {
      "choco": "choco install duf",
      "scoop": "scoop install duf",
      "winget": "winget install muesli.duf"
    },
    "repo": "muesli/duf",
    "stars": 15264,
    "url": "https://github.com/muesli/duf"
  },
  "excel_mcp_server": {
    "added": "2026-07-04",
    "candidates": [
      "excel-mcp",
      "excel-mcp.exe",
      "excel-mcp-server",
      "excel_mcp_server"
    ],
    "command": "excel-mcp or uvx excel-mcp-server",
    "desc": "A Model Context Protocol server for Excel file manipulation",
    "exe": "excel_mcp_server",
    "repo": "haris-musa/excel-mcp-server",
    "stars": 3984,
    "url": "https://github.com/haris-musa/excel-mcp-server"
  },
  "eza": {
    "added": "2026-08-16",
    "command": "eza --long --git --icons [PATH]",
    "desc": "eza is a modern, maintained replacement for the 'ls' command. Written in Rust, it adds git-awareness, icons, colors, tree view, and machine-readable --json output \u2014 ideal for programmatic directory enumeration from CoAgent.",
    "exe": "eza",
    "install": {
      "scoop": "scoop install eza",
      "winget": "winget install eza-community.eza"
    },
    "repo": "eza-community/eza",
    "stars": 22950,
    "url": "https://github.com/eza-community/eza"
  },
  "fd": {
    "added": "2026-08-09",
    "command": "fd [PATTERN] [PATH]",
    "desc": "fd is a simple, fast and user-friendly alternative to the 'find' command. It respects .gitignore, uses smart case-sensitivity, and is blazingly fast. Written in Rust.",
    "exe": "fd",
    "install": {
      "choco": "choco install fd",
      "scoop": "scoop install fd",
      "winget": "winget install sharkdp.fd"
    },
    "repo": "sharkdp/fd",
    "stars": 44020,
    "url": "https://github.com/sharkdp/fd"
  },
  "ffmpeg": {
    "added": "2026-08-18",
    "candidates": [
      "C:\\ffmpeg\\bin\\ffmpeg.exe",
      "C:\\Program Files\\ffmpeg\\bin\\ffmpeg.exe",
      "C:\\Program Files (x86)\\ffmpeg\\bin\\ffmpeg.exe"
    ],
    "command": "ffmpeg -i <input> [options] <output>",
    "desc": "FFmpeg is the universal media toolkit \u2014 decode/encode/transcode, mux/demux, stream, filter and play nearly any audio/video format. Powers media probing, transcoding, audio extraction, frame capture, and GIF creation for CoAgent's media/vision pipelines.",
    "exe": "ffmpeg",
    "install": {
      "scoop": "scoop install ffmpeg",
      "winget": "winget install Gyan.FFmpeg"
    },
    "repo": "FFmpeg/FFmpeg",
    "stars": 63418,
    "url": "https://github.com/FFmpeg/FFmpeg"
  },
  "fsutil": {
    "added": "2026-07-17",
    "command": "fsutil <fsinfo|file|volume|behavior|dirty|quota|repair|sparse|usn|hardlink|reparsepoint>",
    "desc": "Built-in Windows filesystem utility \u2014 query file info, disk geometry, volume info, NTFS file system, hard links, sparse files, file system statistics, disk quotas, and USN journal",
    "exe": "fsutil.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/fsutil"
  },
  "fzf": {
    "added": "2026-08-10",
    "command": "fzf [--filter PATTERN] [--height LINES] [--multi]",
    "desc": "fzf is a general-purpose command-line fuzzy finder. Filter anything \u2014 files, processes, command history, git branches \u2014 with interactive fuzzy matching. Supports --filter for non-interactive mode ideal for automation pipelines.",
    "endpoints": {
      "/auto/fzf/filter": "POST \u2014 fuzzy-filter a list of strings against a query",
      "/auto/fzf/info": "Feature metadata, install status, version",
      "/auto/fzf/ping": "Health check",
      "/auto/fzf/search": "POST \u2014 fuzzy-search a directory tree for matching files"
    },
    "exe": "fd",
    "install": {
      "scoop": "scoop install fzf",
      "winget": "winget install junegunn.fzf"
    },
    "repo": "junegunn/fzf",
    "stars": 82485,
    "url": "https://github.com/junegunn/fzf"
  },
  "ghidra": {
    "added": "2026-06-30",
    "desc": "NSA's reverse engineering framework \u2014 disassembly, decompilation, scripting, and binary analysis platform",
    "exe": "ghidra",
    "repo": "NationalSecurityAgency/ghidra",
    "stars": 54000,
    "url": "https://github.com/NationalSecurityAgency/ghidra"
  },
  "gpt4all": {
    "added": "2026-06-30",
    "desc": "Local LLM inference on CPU \u2014 GPT4All runs models locally on any machine without GPU",
    "exe": "gpt4all",
    "repo": "nomic-ai/gpt4all",
    "stars": 72000,
    "url": "https://github.com/nomic-ai/gpt4all"
  },
  "gsudo": {
    "added": "2026-08-05",
    "command": "gsudo [command]",
    "desc": "Sudo for Windows \u2014 run elevated commands with UAC. Enables CoAgent to execute admin-privileged operations like service control, registry writes, and system configuration changes.",
    "exe": "gsudo",
    "install": {
      "choco": "choco install gsudo",
      "scoop": "scoop install gsudo",
      "winget": "winget install gerardog.gsudo"
    },
    "modes": [
      "gsudo [cmd]         - Run cmd elevated (UAC prompt)",
      "gsudo -k             - Terminate all cached gsudo sessions",
      "gsudo config CacheMode Disabled - Disable credential cache"
    ],
    "repo": "gerardog/gsudo",
    "stars": 6019,
    "url": "https://github.com/gerardog/gsudo"
  },
  "hexyl": {
    "added": "2026-08-18",
    "command": "hexyl [OPTIONS] <FILE>",
    "desc": "hexyl is a colorful command-line hex viewer that renders binary files as a terminal-friendly hex dump with an optional character panel, byte-range slicing, and offset skipping \u2014 ideal for binary and reverse-engineering inspection.",
    "exe": "hexyl",
    "install": {
      "choco": "choco install hexyl",
      "scoop": "scoop install hexyl",
      "winget": "winget install sharkdp.hexyl"
    },
    "repo": "sharkdp/hexyl",
    "stars": 10259,
    "url": "https://github.com/sharkdp/hexyl"
  },
  "hyperfine": {
    "added": "2026-08-20",
    "command": "hyperfine -N -w 3 -r 10 --export-json out.json 'cmd1' 'cmd2'",
    "desc": "hyperfine is a command-line benchmarking tool that measures and compares the runtime of shell commands with statistical rigor (warmup runs, multiple samples, mean/min/max, relative speedup) and exports results as JSON/CSV/Markdown \u2014 ideal for measuring CoAgent endpoint latency and detecting performance regressions.",
    "exe": "hyperfine",
    "install": {
      "choco": "choco install hyperfine",
      "scoop": "scoop install hyperfine",
      "winget": "winget install sharkdp.hyperfine"
    },
    "repo": "sharkdp/hyperfine",
    "stars": 28681,
    "url": "https://github.com/sharkdp/hyperfine"
  },
  "icacls": {
    "added": "2026-07-15",
    "command": "icacls <path> [/grant <user>:<perm>[...]] [/deny <user>:<perm>[...]] [/remove <user>] [/setowner <user>] [/inheritance:{e|d|r}] [/save <file> [/t]] [/restore <file> [/t]]",
    "desc": "Built-in Windows permission management \u2014 view file/folder security descriptors with detailed ACE entries (user/group, access rights, inheritance flags), grant/deny/remove specific permissions (R/W/X/F/M), set ownership, enable/disable inheritance, backup and restore ACLs to/from file, and check effective permissions for users/groups",
    "exe": "icacls.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/icacls"
  },
  "imagemagick": {
    "added": "2026-07-12",
    "candidates": [
      "magick",
      "magick.exe",
      "convert",
      "convert.exe",
      "identify",
      "identify.exe"
    ],
    "command": "magick <convert|identify|mogrify|composite|montage|compare>",
    "desc": "ImageMagick is a free, open-source software suite for creating, editing, converting, and displaying images. Supports 200+ formats via CLI (magick/convert/identify/mogrify/composite)",
    "exe": "imagemagick",
    "repo": "ImageMagick/ImageMagick",
    "stars": 16934,
    "url": "https://github.com/ImageMagick/ImageMagick"
  },
  "ipconfig": {
    "added": "2026-07-14",
    "command": "ipconfig [/allcompartments] [/all] [/renew [adapter]] [/release [adapter]] [/flushdns] [/displaydns] [/registerdns] [/showclassid adapter] [/setclassid adapter [classid]]",
    "desc": "Built-in Windows network configuration \u2014 display all adapter configurations (IP addresses, subnet masks, default gateways, DNS servers, MAC addresses/WINS servers/DHCP status), release/renew DHCP leases, flush and display DNS resolver cache, register DNS names with DHCP, show DNS resolver cache statistics, and show DHCP class IDs for all adapters",
    "exe": "ipconfig.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/ipconfig"
  },
  "jq": {
    "added": "2026-08-21",
    "command": "jq [--raw-output] [--compact-output] [--slurp] '<filter>' [file.json]",
    "desc": "jq is a lightweight and flexible command-line JSON processor - the de-facto standard for filtering, transforming, and extracting data from JSON. Pipe any JSON API response, config file, or log through a jq filter to reshape it, select fields, compute aggregates, and emit compact or raw output. Machine-readable and subprocess-friendly, it slots directly into CoAgent automation pipelines.",
    "endpoints": {
      "/auto/jq/query": "POST - run a jq filter against JSON input (inline string or file path)",
      "/auto/jq/validate": "POST - validate that input is well-formed JSON",
      "/auto/jq/info": "Feature metadata, install status, version",
      "/auto/jq/ping": "Health check"
    },
    "exe": "jq",
    "install": {
      "choco": "choco install jq",
      "scoop": "scoop install jq",
      "winget": "winget install jqlang.jq"
    },
    "repo": "jqlang/jq",
    "stars": 35476,
    "url": "https://github.com/jqlang/jq"
  },
  "just": {
    "added": "2026-08-11",
    "command": "just [--list] [--summary] [--dump] [recipe] [args...]",
    "desc": "just is a command runner \u2014 like make but focused on commands, not builds. Define recipes in a justfile (or Justfile) and run them with 'just <recipe>'. Supports arguments, dependencies, .env loading, and shell completions. Perfect for project automation scripts that live alongside code.",
    "endpoints": {
      "/auto/just/dump": "GET \u2014 dump the parsed justfile as JSON",
      "/auto/just/info": "Feature metadata, install status, version",
      "/auto/just/list": "GET \u2014 list all recipes in a justfile (optionally filter by path)",
      "/auto/just/ping": "Health check",
      "/auto/just/run": "POST \u2014 run a just recipe with optional arguments"
    },
    "exe": "just",
    "install": {
      "scoop": "scoop install just",
      "winget": "winget install casey.just"
    },
    "repo": "casey/just",
    "stars": 35250,
    "url": "https://github.com/casey/just"
  },
  "komorebi": {
    "added": "2026-07-05",
    "command": "komorebic <subcommand>",
    "desc": "A tiling window manager for Windows \u2014 manage window layouts, workspaces, focus, and tiling state via komorebic CLI",
    "exe": "komorebic.exe",
    "repo": "LGUG2Z/komorebi",
    "stars": 14864,
    "url": "https://github.com/LGUG2Z/komorebi"
  },
  "kopia": {
    "added": "2026-07-20",
    "command": "kopia [command] [flags]",
    "desc": "Cross-platform backup tool for Windows, macOS & Linux with fast incremental backups, client-side end-to-end encryption, compression and data deduplication. CLI and GUI included.",
    "exe": "kopia.exe",
    "repo": "kopia/kopia",
    "stars": 13700,
    "url": "https://github.com/kopia/kopia"
  },
  "llama_cpp": {
    "added": "2026-08-15",
    "command": "llama-server -m model.gguf --port 8080",
    "desc": "llama.cpp is the C/C++ inference engine behind most local LLM serving. Its llama-server binary exposes an OpenAI-compatible REST API (/health, /v1/models, /v1/completions, /v1/chat/completions, /v1/embeddings) that can run quantized GGUF models on CPU or GPU. This route lets CoAgent discover a running llama-server, list its loaded models, generate text, chat, and produce embeddings \u2014 a direct bridge to whatever model is already being served locally.",
    "endpoints": {
      "/auto/llama_cpp/chat": "POST \u2014 chat completion (/v1/chat/completions)",
      "/auto/llama_cpp/embeddings": "POST \u2014 embedding vector (/v1/embeddings)",
      "/auto/llama_cpp/generate": "POST \u2014 text completion (/v1/completions)",
      "/auto/llama_cpp/health": "GET \u2014 llama-server /health status",
      "/auto/llama_cpp/info": "Feature metadata, binary detection, server reachability",
      "/auto/llama_cpp/models": "GET \u2014 loaded models (/v1/models)",
      "/auto/llama_cpp/ping": "Health check"
    },
    "exe": "llama_cpp",
    "install": {
      "build": "cmake -B build && cmake --build build --config Release",
      "manual": "Download prebuilt Windows binaries from github.com/ggml-org/llama.cpp/releases"
    },
    "repo": "ggml-org/llama.cpp",
    "stars": 124019,
    "url": "https://github.com/ggml-org/llama.cpp"
  },
  "mkcert": {
    "added": "2026-07-20",
    "command": "mkcert [flags] domain1 [domain2 ...]",
    "desc": "Simple zero-config tool to make locally trusted development certificates with any hostnames you'd like. Automatically installs CA in system trust store.",
    "exe": "mkcert.exe",
    "repo": "FiloSottile/mkcert",
    "stars": 59345,
    "url": "https://github.com/FiloSottile/mkcert"
  },
  "netsh": {
    "added": "2026-07-08",
    "command": "netsh <interface|wlan|advfirewall|dnsclient|http|winhttp|bridge>",
    "desc": "Built-in Windows network shell \u2014 manage Wi-Fi profiles/interfaces, firewall rules (advfirewall), TCP/IP settings, DNS client cache, network interfaces, HTTP settings, network bridge, routing table, proxy configuration",
    "exe": "netsh.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-server/networking/technologies/netsh/netsh-contexts"
  },
  "nmap": {
    "added": "2026-07-12",
    "candidates": [
      "nmap",
      "nmap.exe"
    ],
    "command": "nmap <target> [options]",
    "desc": "Nmap (Network Mapper) is a free and open-source utility for network discovery, port scanning, OS fingerprinting, service/version detection, and security auditing",
    "exe": "nmap",
    "repo": "nmap/nmap",
    "stars": 13179,
    "url": "https://github.com/nmap/nmap"
  },
  "obs_studio": {
    "added": "2026-06-30",
    "desc": "Open-source streaming/recording software \u2014 scene composition, source filters, transitions, and capture cards",
    "exe": "obs_studio",
    "repo": "obsproject/obs-studio",
    "stars": 62000,
    "url": "https://github.com/obsproject/obs-studio"
  },
  "ollama": {
    "added": "2026-08-15",
    "command": "ollama run <model> \"<prompt>\"",
    "desc": "Ollama runs open-weight LLMs (Kimi-K2.6, GLM-5.2, DeepSeek, Qwen, Llama, gpt-oss) locally with a one-line install. It exposes a clean REST API on 127.0.0.1:11434 and a CLI for pulling, serving, generating, and embedding. This route lets CoAgent list models, pull new ones, run non-streaming generation/chat, and produce embeddings \u2014 a local reasoning backend the agent can call without any cloud dependency.",
    "endpoints": {
      "/auto/ollama/chat": "POST \u2014 chat completion (messages array)",
      "/auto/ollama/embeddings": "POST \u2014 embedding vector for a prompt",
      "/auto/ollama/generate": "POST \u2014 non-streaming text generation",
      "/auto/ollama/info": "Feature metadata, install status, server reachability",
      "/auto/ollama/list": "GET \u2014 local models (from /api/tags)",
      "/auto/ollama/ping": "Health check",
      "/auto/ollama/ps": "GET \u2014 currently loaded models (from /api/ps)",
      "/auto/ollama/pull": "POST \u2014 pull a model by name",
      "/auto/ollama/show": "GET \u2014 model metadata (param size, quantization, template)"
    },
    "exe": "ollama",
    "install": {
      "scoop": "scoop install ollama",
      "winget": "winget install Ollama.Ollama"
    },
    "repo": "ollama/ollama",
    "stars": 178596,
    "url": "https://github.com/ollama/ollama"
  },
  "open_interpreter": {
    "added": "2026-06-30",
    "desc": "Natural language computer control \u2014 lets LLMs run code and control the desktop",
    "exe": "open_interpreter",
    "repo": "openinterpreter/open-interpreter",
    "stars": 58000,
    "url": "https://github.com/openinterpreter/open-interpreter"
  },
  "pandoc": {
    "added": "2026-08-22",
    "command": "pandoc [OPTIONS] <input> -f <from> -t <to> [-o <output>]",
    "desc": "Pandoc is a universal document converter that transforms between hundreds of markup and document formats \u2014 Markdown, HTML, DOCX, PDF (via engine), LaTeX, EPUB, reStructuredText, MediaWiki, plain text, and more. It is subprocess-callable and ideal for CoAgent document pipelines: convert generated reports and READMEs between formats, extract plain text from rich docs, and emit standalone HTML/PDF output. Reads stdin or a file and writes to stdout or an output path.",
    "endpoints": {
      "/auto/pandoc/convert": "POST \u2014 convert inline text or a file between any supported formats",
      "/auto/pandoc/formats": "GET \u2014 list supported input/output formats",
      "/auto/pandoc/info": "Feature metadata, install status, version",
      "/auto/pandoc/ping": "Health check"
    },
    "exe": "pandoc",
    "install": {
      "choco": "choco install pandoc",
      "scoop": "scoop install pandoc",
      "winget": "winget install JohnMacFarlane.Pandoc"
    },
    "repo": "jgm/pandoc",
    "stars": 45976,
    "url": "https://github.com/jgm/pandoc"
  },
  "pe_sieve": {
    "added": "2026-08-13",
    "command": "pe-sieve.exe /pid <PID> [/json] [/dmode <A|D|V|U|R|N>] [/quiet] [/minidmp] [/dir <out>]",
    "desc": "PE-sieve is a lightweight process scanner that detects malware running on the system and dumps the malicious material for analysis. It recognizes and dumps replaced/injected PEs, shellcode, inline hooks, and other in-memory patches \u2014 including process hollowing, process doppelgaenging, and reflective DLL injection. Runs as a single-process scanner (EXE) or embeddable DLL. Emits a JSON report with /json.",
    "endpoints": {
      "/auto/pe_sieve/info": "Feature metadata, install status, version",
      "/auto/pe_sieve/ping": "Health check",
      "/auto/pe_sieve/scan": "POST \u2014 scan a live process by PID for implants/injections (json, dmode, quiet, minidump, dir)"
    },
    "exe": "pe_sieve",
    "install": {
      "manual": "Download pe-sieve64.zip from https://github.com/hasherezade/pe-sieve/releases and extract to a folder on PATH (or C:\\tools\\pe-sieve)",
      "note": "Not published on winget or scoop. Best-effort: place pe-sieve.exe in a PATH dir."
    },
    "repo": "hasherezade/pe-sieve",
    "stars": 3853,
    "url": "https://github.com/hasherezade/pe-sieve"
  },
  "photoshop_mcp": {
    "added": "2026-07-04",
    "command": "npx @photoshops/mcp-server",
    "desc": "MCP server for Adobe Photoshop automation \u2014 50+ tools for design, image editing, workflow",
    "exe": "npx",
    "repo": "alisaitteke/photoshop-mcp",
    "stars": 155,
    "url": "https://github.com/alisaitteke/photoshop-mcp"
  },
  "plandex": {
    "added": "2026-06-30",
    "desc": "AI coding agent for terminal \u2014 plans and builds large-scale software changes autonomously",
    "exe": "plandex",
    "repo": "plandex-ai/plandex",
    "stars": 11000,
    "url": "https://github.com/plandex-ai/plandex"
  },
  "playwright": {
    "added": "2026-06-30",
    "desc": "Cross-browser automation framework \u2014 reliable end-to-end testing with auto-waiting and browser context isolation",
    "exe": "playwright",
    "repo": "microsoft/playwright",
    "stars": 72000,
    "url": "https://github.com/microsoft/playwright"
  },
  "powercfg": {
    "added": "2026-07-08",
    "command": "powercfg <list|query|changename|duplicatescheme|delete|setactive|getactivescheme|change|hibernate|sleepstudy|batteryreport>",
    "desc": "Built-in Windows power management \u2014 enumerate power schemes, query/subgroup settings, set active plan, configure sleep/hibernate/display timeouts, generate battery health report",
    "exe": "powercfg.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-hardware/operations/powercfg"
  },
  "powertoys": {
    "added": "2026-06-30",
    "desc": "Windows system utilities \u2014 FancyZones, PowerRename, Keyboard Manager, and advanced window management tools",
    "exe": "powertoys",
    "repo": "microsoft/PowerToys",
    "stars": 115000,
    "url": "https://github.com/microsoft/PowerToys"
  },
  "procs": {
    "added": "2026-08-12",
    "command": "procs [--json] [--watch] [--tree] [--only-name <name>] [--or] [--sorta cpu|mem] [PID...]",
    "desc": "procs is a modern replacement for ps written in Rust. It outputs process information with colored terminal output by default, but its killer feature for automation is native JSON output (--json). Filters by name, PID, user, CPU/memory usage, and more. Supports tree view, watch mode, and customizable columns. Perfect for programmatic process monitoring.",
    "endpoints": {
      "/auto/procs/find": "GET \u2014 find process by name/PID with detail",
      "/auto/procs/info": "Feature metadata, install status, version",
      "/auto/procs/kill": "POST \u2014 kill a process by PID (force option)",
      "/auto/procs/list": "GET \u2014 list all processes as JSON (optional filters: name, pid, user)",
      "/auto/procs/ping": "Health check",
      "/auto/procs/tree": "GET \u2014 process tree view as JSON"
    },
    "exe": "procs",
    "install": {
      "scoop": "scoop install procs",
      "winget": "winget install procs"
    },
    "repo": "dalance/procs",
    "stars": 6131,
    "url": "https://github.com/dalance/procs"
  },
  "pywinauto": {
    "added": "2026-06-30",
    "desc": "Python GUI automation for Windows \u2014 send mouse/keyboard, manage windows and controls via UIA and Win32 APIs",
    "exe": "pywinauto",
    "repo": "nickie/pywinauto",
    "stars": 5200,
    "url": "https://github.com/nickie/pywinauto"
  },
  "rapidocr": {
    "added": "2026-06-30",
    "command": "rapidocr -img <image>",
    "desc": "Cross-platform OCR engine using ONNX Runtime for text detection, recognition, and table extraction",
    "exe": "rapidocr.exe",
    "repo": "RapidAI/RapidOCR",
    "stars": 3500,
    "url": "https://github.com/RapidAI/RapidOCR"
  },
  "rclone": {
    "added": "2026-08-23",
    "candidates": [
      "C:\\Program Files\\rclone\\rclone.exe",
      "C:\\Program Files (x86)\\rclone\\rclone.exe"
    ],
    "command": "rclone <listremotes|lsjson|size|about|sync|copy|check> [args]",
    "desc": "rclone is 'rsync for cloud storage' - a single Go binary that lists, syncs, copies and manages files across 80+ providers (Google Drive, S3, OneDrive, Dropbox, Backblaze B2, SFTP, WebDAV, etc.). Subprocess-callable with --json output, so CoAgent can enumerate configured remotes, list files, measure usage/quota, and run automated cloud sync and backup jobs.",
    "endpoints": {
      "/auto/rclone/about": "POST - storage quota/usage for a remote (rclone about remote: --json)",
      "/auto/rclone/check": "POST - integrity-check two paths (rclone check src: dst:)",
      "/auto/rclone/copy": "POST - copy files from source to destination",
      "/auto/rclone/info": "Feature metadata, install status, version",
      "/auto/rclone/list": "POST - list files in a remote path as JSON (rclone lsjson)",
      "/auto/rclone/ping": "Health check",
      "/auto/rclone/remotes": "GET - list configured remotes (rclone listremotes --json)",
      "/auto/rclone/size": "POST - total size + object count of a remote path",
      "/auto/rclone/sync": "POST - one-way sync source to destination (dry-run option)"
    },
    "exe": "rclone",
    "install": {
      "scoop": "scoop install rclone",
      "winget": "winget install Rclone.Rclone"
    },
    "repo": "rclone/rclone",
    "stars": 59324,
    "url": "https://github.com/rclone/rclone"
  },
  "reg": {
    "added": "2026-07-10",
    "command": "reg <query|add|delete|copy|export|import|save|restore|load|unload|compare|flags>",
    "desc": "Built-in Windows Registry CLI \u2014 query/read registry keys and values, add/modify keys and values, delete keys/values, export/import .reg files, compare registry snapshots, copy keys across hives",
    "exe": "reg.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/reg"
  },
  "restic": {
    "added": "2026-08-23",
    "candidates": [
      "C:\\Program Files\\restic\\restic.exe",
      "C:\\Program Files (x86)\\restic\\restic.exe"
    ],
    "command": "restic <init|backup|snapshots|restore|stats|check> [args]",
    "desc": "restic is a fast, secure, deduplicated, end-to-end encrypted backup program written in Go. Versioned snapshots with AES-256 encryption. Fully CLI-driven with --json output and RESTIC_REPOSITORY / RESTIC_PASSWORD env vars, so CoAgent can run automated encrypted backup and restore jobs over local, SFTP, S3, and rclone backends.",
    "endpoints": {
      "/auto/restic/backup": "POST - back up a path into the repository (restic backup --json)",
      "/auto/restic/init": "POST - initialize a new repository (restic init)",
      "/auto/restic/info": "Feature metadata, install status, version",
      "/auto/restic/ping": "Health check",
      "/auto/restic/restore": "POST - restore a snapshot to a target directory",
      "/auto/restic/snapshots": "GET - list snapshots in the repository (--json)",
      "/auto/restic/stats": "GET - repository statistics (--json)"
    },
    "exe": "restic",
    "install": {
      "scoop": "scoop install restic",
      "winget": "winget install restic.restic"
    },
    "repo": "restic/restic",
    "stars": 35669,
    "url": "https://github.com/restic/restic"
  },
  "ripgrep": {
    "added": "2026-08-08",
    "command": "rg [PATTERN] [PATH]",
    "desc": "ripgrep recursively searches directories for a regex pattern while respecting gitignore rules. Blazing fast grep alternative written in Rust.",
    "exe": "rg",
    "install": {
      "choco": "choco install ripgrep",
      "scoop": "scoop install ripgrep",
      "winget": "winget install BurntSushi.ripgrep.MSVC"
    },
    "repo": "BurntSushi/ripgrep",
    "stars": 67118,
    "url": "https://github.com/BurntSushi/ripgrep"
  },
  "rufus": {
    "added": "2026-07-24",
    "cli": "rufus.exe /create /iso:\"<path>\" /drive:<letter>",
    "cli_params": [
      "/create",
      "/iso:",
      "/drive:",
      "/target:layout",
      "/volume_label:",
      "/no_2fa"
    ],
    "desc": "The Reliable USB Formatting Utility. Create bootable USB drives from ISOs, format USB drives, create Windows To Go drives, and more.",
    "exe": "rufus.exe",
    "repo": "pbatard/rufus",
    "stars": 37019,
    "url": "https://github.com/pbatard/rufus"
  },
  "sc": {
    "added": "2026-07-14",
    "command": "sc [<server>] query [<service>] | qc | start | stop | pause | continue | config | failure",
    "desc": "Built-in Windows Service Control \u2014 list all services with state/type, query individual service details (name, display name, PID, type, dependencies), start/stop/pause/resume services, configure service startup type (auto, manual, disabled), set failure recovery actions, query service dependencies, and manage service security descriptors",
    "exe": "sc.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/sc-query"
  },
  "schtasks": {
    "added": "2026-07-17",
    "command": "schtasks <Query|Create|Run|End|Change|Delete> [/S system] [/U user] [/P password]",
    "desc": "Built-in Windows Task Scheduler CLI \u2014 query/create/run/change/end/delete scheduled tasks, query task folders, view task details, manage task scheduler state",
    "exe": "schtasks.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/schtasks"
  },
  "scrcpy": {
    "added": "2026-08-12",
    "command": "scrcpy [--list-displays] [--no-window] [--record=file.mp4] [--video-source=camera]",
    "desc": "scrcpy provides display and control of Android devices connected via USB or TCP/IP. Mirror your phone screen, record video, use the device camera as a webcam, and automate interactions \u2014 all from the command line. Supports headless operation with --no-window for server-side automation.",
    "endpoints": {
      "/auto/scrcpy/devices": "GET \u2014 list connected Android devices via adb",
      "/auto/scrcpy/displays": "GET \u2014 list available displays on connected device",
      "/auto/scrcpy/info": "Feature metadata, install status, version",
      "/auto/scrcpy/ping": "Health check",
      "/auto/scrcpy/record": "POST \u2014 start/stop headless screen recording"
    },
    "exe": "adb",
    "install": {
      "scoop": "scoop install scrcpy",
      "winget": "winget install Genymobile.scrcpy"
    },
    "repo": "Genymobile/scrcpy",
    "stars": 147497,
    "url": "https://github.com/Genymobile/scrcpy"
  },
  "sd": {
    "added": "2026-08-17",
    "command": "sd [--preview] [--fixed-strings] <find> <replace_with> [files...]",
    "desc": "sd is an intuitive find & replace CLI (a friendlier sed alternative). It uses JavaScript-flavored regex, avoids sed's confusing escaping, and works across files, directories, and stdin \u2014 ideal for CoAgent to script safe text transformations with a built-in dry-run preview.",
    "endpoints": {
      "/auto/sd/info": "Feature metadata, install status, version",
      "/auto/sd/ping": "Health check",
      "/auto/sd/replace": "POST \u2014 find & replace across a file, directory, or stdin text (with dry-run preview)"
    },
    "exe": "sd",
    "install": {
      "scoop": "scoop install sd",
      "winget": "winget install chmln.sd"
    },
    "repo": "chmln/sd",
    "stars": 7305,
    "url": "https://github.com/chmln/sd"
  },
  "sfc": {
    "added": "2026-07-09",
    "command": "sfc /scannow /verifyonly /verifyfile=<path>",
    "desc": "Built-in Windows System File Checker \u2014 scan and verify integrity of protected system files, repair corrupted files, log verification results, check last scan status",
    "exe": "sfc.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/sfc"
  },
  "sharex": {
    "added": "2026-07-23",
    "cli_actions": [
      "RectangleRegion",
      "PrintScreen",
      "ClipboardUpload",
      "ScreenColorPicker",
      "FileUpload",
      "OCR",
      "HashCheck",
      "Metadata",
      "ImageEditor",
      "VideoConverter",
      "PinToScreen",
      "ImageBeautifier",
      "ImageEffects",
      "ImageViewer",
      "StripMetadata",
      "QRCode"
    ],
    "command": "ShareX.exe [action] [file]",
    "desc": "Screen capture, file sharing and productivity tool. Supports region capture, screen recording, OCR, color picker, file upload, image editing, and more.",
    "exe": "tesseract.exe",
    "repo": "ShareX/ShareX",
    "stars": 38775,
    "url": "https://github.com/ShareX/ShareX"
  },
  "sharpdxscreencapture": {
    "added": "2026-06-30",
    "command": "SharpDxScreenCapture.exe --output <file>",
    "desc": "High-performance screen capture for Windows using DirectX/SharpDX for low-latency frame grabbing",
    "exe": "sharpdxscreencapture",
    "repo": "AnderssonPeter/SharpDxScreenCapture",
    "stars": 400,
    "url": "https://github.com/AnderssonPeter/SharpDxScreenCapture"
  },
  "shutdown": {
    "added": "2026-07-15",
    "command": "shutdown [/i | /l | /s | /r | /g | /a | /p | /h | /hybrid] [/f] [/m \\\\<computer>] [/t <seconds>] [/d <p>:<rr>:<c>] [/c <comment>]",
    "desc": "Built-in Windows system power management \u2014 shutdown (with delay, message, reason), restart (with delay, message, reason), logoff current session, hibernate/sleep, abort pending shutdown, remote machine shutdown/restart (with credentials), and forced termination of running applications on shutdown",
    "exe": "wevtutil.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/shutdown"
  },
  "systeminfo": {
    "added": "2026-07-13",
    "command": "systeminfo [/S system] [/U username] [/FO format]",
    "desc": "Built-in Windows system information \u2014 query OS version, build number, system type, total/free physical and virtual memory, processor count, hotfix list, uptime, boot device, time zone, and detailed configuration",
    "exe": "systeminfo.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/systeminfo"
  },
  "takeown": {
    "added": "2026-07-21",
    "command": "takeown /F <path> [/R] [/A] [/D Y|N] [/SKIPSL]",
    "desc": "Built-in Windows file ownership recovery \u2014 take ownership of files/folders recursively, assign to current user or Administrators group, skip symlinks, operate on remote systems",
    "exe": "takeown.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/takeown"
  },
  "taskkill": {
    "added": "2026-07-16",
    "command": "taskkill [/s computer] [/u domain\\user [/p password]] [/fi filter] [/pid pid|/im imagename] [/f] [/t]",
    "desc": "Built-in Windows Process Terminator \u2014 kill processes by PID, image name, or filter; force terminate, kill process trees, remote process termination, filter by window state/modules/services",
    "exe": "taskkill.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/taskkill"
  },
  "tasklist": {
    "added": "2026-07-13",
    "command": "tasklist [/S system] [/M module] [/V] [/FI filter] [/FO format] & taskkill [/F] [/IM name | /PID pid]",
    "desc": "Built-in Windows process management \u2014 list all processes with PID/session/memory details, filter by name/user/PID/session, kill processes by PID or image name, force-terminate hung processes",
    "exe": "taskkill.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/tasklist"
  },
  "tmuxp": {
    "added": "2026-06-30",
    "desc": "Session manager for tmux \u2014 manage multiple terminal sessions with YAML configs and workspace restoration",
    "exe": "tmuxp",
    "repo": "tmux-python/tmuxp",
    "stars": 5500,
    "url": "https://github.com/tmux-python/tmuxp"
  },
  "topgrade": {
    "added": "2026-08-14",
    "command": "topgrade [--dry-run] [--yes] [--only <steps>] [--disable <steps>] [--cleanup]",
    "desc": "topgrade detects and upgrades every package manager and tool on your system in a single pass: winget, scoop, chocolatey, pip, npm, cargo, Windows Update, and more. One command keeps the entire machine current \u2014 perfect for autonomous self-maintenance. Supports --dry-run to preview, --only/--disable to scope steps, and --yes for unattended runs.",
    "endpoints": {
      "/auto/topgrade/config": "GET \u2014 locate the topgrade config file",
      "/auto/topgrade/dry-run": "GET \u2014 preview what would be upgraded (no changes applied)",
      "/auto/topgrade/info": "Feature metadata, install status, version",
      "/auto/topgrade/ping": "Health check",
      "/auto/topgrade/run": "POST \u2014 run system-wide upgrades (optional only/disable step filters, cleanup)"
    },
    "exe": "topgrade",
    "install": {
      "scoop": "scoop install topgrade",
      "winget": "winget install topgrade-rs.topgrade"
    },
    "repo": "topgrade-rs/topgrade",
    "stars": 4391,
    "url": "https://github.com/topgrade-rs/topgrade"
  },
  "trippy": {
    "added": "2026-08-05",
    "command": "trip [OPTIONS] [TARGETS]...",
    "desc": "Network diagnostic tool combining traceroute and ping with MTR-style analysis. Supports JSON, CSV, pretty, markdown, and stream output modes. Works with ICMP, UDP, and TCP protocols.",
    "exe": "trip",
    "install": {
      "cargo": "cargo install trippy",
      "scoop": "scoop install trippy",
      "winget": "winget install fujiapple852.trippy"
    },
    "modes": [
      "tui      - Interactive terminal UI (default)",
      "stream   - Continuous stream of tracing data",
      "pretty   - Pretty text table report",
      "markdown - Markdown table report",
      "csv      - CSV report",
      "json     - JSON report",
      "dot      - Graphviz DOT output",
      "flows    - Display all flows",
      "silent   - No output, just run"
    ],
    "protocols": [
      "icmp",
      "udp",
      "tcp"
    ],
    "repo": "fujiapple852/trippy",
    "stars": 7459,
    "url": "https://github.com/fujiapple852/trippy"
  },
  "uv": {
    "added": "2026-08-22",
    "command": "uv [pip|run|tool|python|venv|sync|build] ...",
    "desc": "uv is an extremely fast Python package and project manager written in Rust \u2014 a single binary that replaces pip, pip-tools, virtualenv, pipx, and more. It installs dependencies 10-100x faster than pip, manages virtual environments, runs scripts with pinned dependencies (inline metadata), and installs managed Python toolchains. Ideal for CoAgent's own dependency management, self-healing Python environments, and running isolated tooling.",
    "endpoints": {
      "/auto/uv/pip_install": "POST \u2014 install packages (list or requirements file) via uv pip",
      "/auto/uv/run": "POST \u2014 run a command or Python script in a managed environment",
      "/auto/uv/info": "Feature metadata, install status, version",
      "/auto/uv/ping": "Health check"
    },
    "exe": "uv",
    "install": {
      "choco": "choco install uv",
      "scoop": "scoop install uv",
      "winget": "winget install astral-sh.uv"
    },
    "repo": "astral-sh/uv",
    "stars": 88966,
    "url": "https://github.com/astral-sh/uv"
  },
  "ventoy": {
    "added": "2026-07-24",
    "cli": "Ventoy2Disk.exe VTOYCLI /I|/U <disk> [options]",
    "cli_params": [
      "VTOYCLI",
      "/I",
      "/U",
      "/GPT",
      "/NOSB",
      "/Drive:",
      "/PhyDrive:"
    ],
    "desc": "Open source tool to create bootable USB drive for ISO/WIM/IMG/VHD(x)/EFI files. With Ventoy, you don't need to format the disk over and over, just copy ISO files to the USB drive and boot them.",
    "exe": "Ventoy2Disk.exe",
    "repo": "ventoy/Ventoy",
    "stars": 78216,
    "url": "https://github.com/ventoy/Ventoy"
  },
  "volatility3": {
    "added": "2026-08-19",
    "candidates": [
      "C:\\Python*\\Scripts\\vol.exe",
      "C:\\Program Files\\Python*\\Scripts\\vol.exe",
      "C:\\Users\\*\\AppData\\Local\\Programs\\Python\\Python*\\Scripts\\vol.exe",
      "C:\\Users\\*\\AppData\\Roaming\\Python\\Python*\\Scripts\\vol.exe"
    ],
    "command": "vol.py -f <memory.dump> <plugin> [plugin-args]",
    "desc": "Volatility 3 is the Volatility Foundation's open-source memory forensics framework. Analyze Windows/Linux/macOS memory dumps from the command line: enumerate processes, network connections, loaded modules, registry hives, command lines, and scan for injected code. Plugins are namespaced (windows.pslist, windows.netscan, windows.malfind, linux.pslist).",
    "exe": "vol.py",
    "install": {
      "pip": "pip install volatility3",
      "git": "git clone https://github.com/volatilityfoundation/volatility3"
    },
    "repo": "volatilityfoundation/volatility3",
    "stars": 4336,
    "url": "https://github.com/volatilityfoundation/volatility3"
  },
  "vssadmin": {
    "added": "2026-07-18",
    "command": "vssadmin <subcommand>",
    "desc": "Built-in Windows Volume Shadow Copy Service administration \u2014 list/create/delete volume shadow copies (snapshots), list providers, storage associations, eligible volumes, subscribed VSS writers, and resize shadow copy storage",
    "exe": "vssadmin.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/vssadmin"
  },
  "wevtutil": {
    "added": "2026-07-16",
    "command": "wevtutil <command> [args]",
    "desc": "Built-in Windows Event Log management \u2014 query, export, archive, and clear event logs from Application/System/Security channels; list log metadata, publishers, subscriptions, and log file paths",
    "exe": "wevtutil.exe",
    "repo": "microsoft/windows",
    "stars": 0,
    "url": "https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/wevtutil"
  },
  "win11debloat": {
    "added": "2026-07-22",
    "cli_params": [
      "RunDefaults",
      "RunDefaultsLite",
      "RunSavedSettings",
      "RemoveApps",
      "RemoveGamingApps",
      "ForceRemoveEdge",
      "DisableTelemetry",
      "DisableBing",
      "DisableCopilot",
      "DisableRecall",
      "DisableWidgets",
      "DisableNotifications",
      "DisableSuggestions",
      "EnableDarkMode",
      "ShowHiddenFolders",
      "ShowKnownFileExt",
      "RevertContextMenu",
      "TaskbarAlignLeft",
      "DisableFastStartup"
    ],
    "desc": "A simple PowerShell script that removes pre-installed apps, disables telemetry, and performs various changes to declutter and customize Windows.",
    "exe": "powershell.exe",
    "repo": "Raphire/Win11Debloat",
    "script": "Win11Debloat.ps1",
    "stars": 53444,
    "url": "https://github.com/Raphire/Win11Debloat"
  },
  "winchronicle": {
    "added": "2026-06-30",
    "desc": "Local-first Windows UI Automation memory for AI agents",
    "exe": "winchronicle",
    "repo": "YSCJRH/WinChronicle",
    "stars": 1,
    "url": "https://github.com/YSCJRH/WinChronicle"
  },
  "windows_ai_toolkit": {
    "added": "2026-06-30",
    "desc": "Windows AI integration tools and MCP servers for desktop automation on Windows",
    "exe": "windows_ai_toolkit",
    "repo": "microsoft/windows-ai-toolkit",
    "stars": 1200,
    "url": "https://github.com/microsoft/windows-ai-toolkit"
  },
  "windows_mcp": {
    "added": "2026-07-06",
    "command": "windows-mcp serve | uvx windows-mcp serve",
    "desc": "MCP Server for Computer Use in Windows \u2014 screenshot, click, type, PowerShell, file system, file system, and app control integration via SSE transport",
    "exe": "uvx",
    "repo": "CursorTouch/Windows-MCP",
    "stars": 6342,
    "url": "https://github.com/CursorTouch/Windows-MCP"
  },
  "winget_cli": {
    "added": "2026-07-07",
    "command": "winget <install|search|list|upgrade|uninstall|export|show>",
    "desc": "Windows Package Manager \u2014 search, install, upgrade, list, uninstall, export, and manage software packages via winget CLI",
    "exe": "winget.exe",
    "repo": "microsoft/winget-cli",
    "stars": 26130,
    "url": "https://github.com/microsoft/winget-cli"
  },
  "xh": {
    "added": "2026-08-14",
    "command": "xh [METHOD] <URL> [name:value headers] [name==value query] [--timeout N] [--follow]",
    "desc": "xh is a friendly and fast HTTP client (a modern curl replacement) written in Rust. Sends requests with clean, structured output, native JSON support, syntax-highlighted responses, and connection reuse that makes it much faster for repeated requests. Ideal for programmatic HTTP from CoAgent when curl is awkward or when you want prettier output.",
    "endpoints": {
      "/auto/xh/headers": "GET \u2014 fetch only response headers for a URL",
      "/auto/xh/info": "Feature metadata, install status, version",
      "/auto/xh/ping": "Health check",
      "/auto/xh/request": "POST \u2014 send an HTTP request (method, url, headers, query, body)"
    },
    "exe": "xh",
    "install": {
      "scoop": "scoop install xh",
      "winget": "winget install ducaale.xh"
    },
    "repo": "ducaale/xh",
    "stars": 8014,
    "url": "https://github.com/ducaale/xh"
  },
  "yq": {
    "added": "2026-08-17",
    "command": "yq [eval] [-p FORMAT] [-o FORMAT] '<expression>' [file]",
    "desc": "yq is a portable command-line processor for YAML, JSON, XML, CSV, TSV, TOML, HCL and properties. It is the jq-equivalent for structured data \u2014 query with jq-style expressions and convert between formats. Perfect for CoAgent to read/write configs and transform API payloads.",
    "endpoints": {
      "/auto/yq/convert": "POST \u2014 convert between YAML/JSON/XML/CSV/TSV/TOML/properties",
      "/auto/yq/info": "Feature metadata, install status, version",
      "/auto/yq/ping": "Health check",
      "/auto/yq/query": "POST \u2014 run a jq-style expression against input"
    },
    "exe": "yq",
    "install": {
      "scoop": "scoop install yq",
      "winget": "winget install mikefarah.yq"
    },
    "repo": "mikefarah/yq",
    "stars": 15842,
    "url": "https://github.com/mikefarah/yq"
  },
  "yt_dlp": {
    "added": "2026-07-11",
    "command": "yt-dlp <url> [options]",
    "desc": "Feature-rich command-line audio/video downloader \u2014 download from YouTube and 1000+ sites with format selection, playlist support, subtitles, and metadata embedding",
    "exe": "yt-dlp.exe",
    "repo": "yt-dlp/yt-dlp",
    "stars": 177236,
    "url": "https://github.com/yt-dlp/yt-dlp"
  },
  "zoxide": {
    "added": "2026-08-10",
    "command": "zoxide [query|add|remove|init] [args]",
    "desc": "zoxide is a smarter cd command, inspired by z and autojump. It remembers which directories you use most frequently, so you can jump to them in just a few keystrokes. Supports fzf integration for interactive selection.",
    "endpoints": {
      "/auto/zoxide/info": "Feature metadata, install status, version",
      "/auto/zoxide/list": "GET \u2014 list all tracked directories ranked by frecency",
      "/auto/zoxide/ping": "Health check",
      "/auto/zoxide/query": "POST \u2014 find best-matching directory for a pattern"
    },
    "exe": "zoxide",
    "install": {
      "scoop": "scoop install zoxide",
      "winget": "winget install ajeetdsouza.zoxide"
    },
    "repo": "ajeetdsouza/zoxide",
    "stars": 38583,
    "url": "https://github.com/ajeetdsouza/zoxide"
  },
  "miller": {
    "added": "2026-08-24",
    "command": "mlr --icsv --ojson <verb> [args]",
    "desc": "Miller (mlr) is like awk/sed/cut/join/sort for name-indexed data (CSV, TSV, tabular JSON, DKVP). Convert between formats, filter, aggregate, and reshape tabular data with a single verb chain. Ships a single statically-linked binary (mlr.exe).",
    "endpoints": {
      "/auto/miller/info": "Feature metadata, install status, version",
      "/auto/miller/ping": "Health check",
      "/auto/miller/convert": "POST \u2014 convert between CSV/TSV/JSON/etc.",
      "/auto/miller/stats": "POST \u2014 summary statistics for a column",
      "/auto/miller/process": "POST \u2014 run a Miller verb chain"
    },
    "exe": "mlr",
    "install": {
      "scoop": "scoop install main/miller",
      "winget": "winget install Miller.Miller"
    },
    "repo": "johnkerl/miller",
    "stars": 10002,
    "url": "https://github.com/johnkerl/miller"
  },
  "tokei": {
    "added": "2026-08-24",
    "command": "tokei [path] --output json",
    "desc": "Tokei counts lines of code \u2014 files, lines, code, comments, and blanks \u2014 grouped by language across 150+ languages. Emits JSON/YAML/CBOR for programmatic consumption. Very fast; handles nested comments and respects .gitignore.",
    "endpoints": {
      "/auto/tokei/info": "Feature metadata, install status, version",
      "/auto/tokei/ping": "Health check",
      "/auto/tokei/count": "POST \u2014 code statistics grouped by language",
      "/auto/tokei/languages": "GET \u2014 list recognized languages",
      "/auto/tokei/files": "POST \u2014 per-file breakdown"
    },
    "exe": "tokei",
    "install": {
      "scoop": "scoop install tokei",
      "winget": "winget install XAMPPRocky.tokei"
    },
    "repo": "XAMPPRocky/tokei",
    "stars": 14848,
    "url": "https://github.com/XAMPPRocky/tokei"
  },
  "jc": {
    "added": "2026-08-25",
    "command": "jc -p --<parser> [data on stdin]",
    "desc": "jc (JSON Convert) converts the output of popular command-line tools, file types, and common strings into structured JSON or YAML. Supports 100+ parsers including Windows ipconfig, netstat, and systeminfo. Pipe raw command output in, get clean JSON out \u2014 ideal for turning legacy text-based tools into machine-readable automation endpoints.",
    "endpoints": {
      "/auto/jc/info": "Feature metadata, install status, version",
      "/auto/jc/ping": "Health check",
      "/auto/jc/parse": "POST \u2014 convert command output text (or run a command via magic syntax) to JSON/YAML",
      "/auto/jc/parsers": "GET \u2014 list available parsers"
    },
    "exe": "jc",
    "install": {
      "pip": "pip install jc",
      "winget": "winget install KellyBrazil.jc"
    },
    "repo": "kellyjonbrazil/jc",
    "stars": 8666,
    "url": "https://github.com/kellyjonbrazil/jc"
  },
  "ruff": {
    "added": "2026-08-25",
    "command": "ruff check <path> --output-format json",
    "desc": "ruff is an extremely fast Python linter and formatter written in Rust (10-100x faster than alternatives). Lint with hundreds of rules, auto-fix violations, and format code \u2014 all with machine-readable JSON output ideal for code-review and self-improvement pipelines.",
    "endpoints": {
      "/auto/ruff/info": "Feature metadata, install status, version",
      "/auto/ruff/ping": "Health check",
      "/auto/ruff/check": "POST \u2014 lint a file/directory (JSON output, optional --fix, --select rules)",
      "/auto/ruff/format": "POST \u2014 format a file/directory (or check-only mode)",
      "/auto/ruff/rule": "GET \u2014 explain a lint rule by code"
    },
    "exe": "ruff",
    "install": {
      "pip": "pip install ruff",
      "scoop": "scoop install ruff",
      "winget": "winget install astral-sh.ruff"
    },
    "repo": "astral-sh/ruff",
    "stars": 49316,
    "url": "https://github.com/astral-sh/ruff"
  },
  "mise": {
    "added": "2026-08-26",
    "command": "mise <ls|current|tasks|exec|run> [args]",
    "desc": "mise-en-place is a polyglot developer tool version manager and task runner (successor to asdf/rtx). Pin per-project versions of Node, Python, Go, Rust, and hundreds more via mise.toml, run named tasks, and set env vars. Emits machine-readable JSON for ls/current/tasks \u2014 ideal for reproducible, script-driven tool setup and project automation.",
    "endpoints": {
      "/auto/mise/info": "Feature metadata, install status, version",
      "/auto/mise/ping": "Health check",
      "/auto/mise/list": "GET \u2014 list installed tools and versions as JSON",
      "/auto/mise/current": "GET \u2014 active tool versions for the current scope",
      "/auto/mise/tasks": "GET \u2014 list tasks defined in mise.toml",
      "/auto/mise/exec": "POST \u2014 run a command under a specific tool version",
      "/auto/mise/run": "POST \u2014 run a named task"
    },
    "exe": "mise",
    "install": {
      "scoop": "scoop install mise",
      "winget": "winget install jdx.mise"
    },
    "repo": "jdx/mise",
    "stars": 33057,
    "url": "https://github.com/jdx/mise"
  },
  "shellcheck": {
    "added": "2026-08-26",
    "command": "shellcheck -f json1 <script>",
    "desc": "ShellCheck is a static analysis tool for shell scripts. It detects syntax errors, semantic issues, and subtle bugs in sh/bash/dash/ksh scripts, with JSON/XML/GCC machine-readable output (json1 format) and auto-fix suggestions. Ideal for auditing scripts in CI and self-improvement pipelines.",
    "endpoints": {
      "/auto/shellcheck/info": "Feature metadata, install status, version",
      "/auto/shellcheck/ping": "Health check",
      "/auto/shellcheck/check": "POST \u2014 lint a shell script (provided as text) with JSON output",
      "/auto/shellcheck/file": "POST \u2014 lint a shell script file by path"
    },
    "exe": "shellcheck",
    "install": {
      "scoop": "scoop install shellcheck",
      "winget": "winget install koalaman.shellcheck"
    },
    "repo": "koalaman/shellcheck",
    "stars": 39929,
    "url": "https://github.com/koalaman/shellcheck"
  },
  "dust": {
    "added": "2026-08-28",
    "command": "dust -j <path>  (JSON disk usage)",
    "desc": "dust is a more intuitive version of du, written in Rust. It shows disk usage as a sorted tree and can emit machine-readable JSON (-j) with per-entry byte sizes and nested children — ideal for automated disk-space auditing and finding the largest files/directories.",
    "endpoints": {
      "/auto/dust/info": "Feature metadata, install status, version",
      "/auto/dust/ping": "Health check",
      "/auto/dust/usage": "POST — disk-usage JSON tree of a path (depth/min-size/apparent-size)",
      "/auto/dust/largest": "POST — top N largest files/directories as JSON"
    },
    "exe": "dust",
    "install": {
      "scoop": "scoop install dust",
      "winget": "winget install bootandy.dust"
    },
    "repo": "bootandy/dust",
    "stars": 12192,
    "url": "https://github.com/bootandy/dust"
  },
  "onefetch": {
    "added": "2026-08-28",
    "command": "onefetch --output json <repo-path>",
    "desc": "onefetch is a command-line Git information tool written in Rust. It summarizes a local repository (project info, language breakdown, commit/contributor stats, license, last change) entirely offline, with machine-readable JSON and YAML output for pipeline-friendly repo metadata.",
    "endpoints": {
      "/auto/onefetch/info": "Feature metadata, install status, version",
      "/auto/onefetch/ping": "Health check",
      "/auto/onefetch/repo": "POST — full repo metadata as JSON",
      "/auto/onefetch/languages": "POST — language breakdown of a repo"
    },
    "exe": "onefetch",
    "install": {
      "scoop": "scoop install onefetch",
      "winget": "winget install o2sh.onefetch"
    },
    "repo": "o2sh/onefetch",
    "stars": 12035,
    "url": "https://github.com/o2sh/onefetch"
  },
  "nushell": {
    "added": "2026-08-29",
    "command": "nu -c \"<script>\"",
    "desc": "Nushell is a modern structured-data shell. Every command emits typed values (tables, records, lists) rather than plain text, so pipelines transform structured data natively and can dump machine-readable JSON via `to json`. Ideal for parsing logs, querying CSV/JSON/YAML, and subprocess-driven data wrangling.",
    "endpoints": {
      "/auto/nushell/info": "Feature metadata, install status, version",
      "/auto/nushell/ping": "Health check",
      "/auto/nushell/eval": "POST - run a Nu script string via nu -c",
      "/auto/nushell/script": "POST - run a .nu script file by path",
      "/auto/nushell/query": "POST - run a Nu expression and return JSON"
    },
    "exe": "nu",
    "install": {
      "scoop": "scoop install nu",
      "winget": "winget install nushell.nushell"
    },
    "repo": "nushell/nushell",
    "stars": 40365,
    "url": "https://github.com/nushell/nushell"
  },
  "glow": {
    "added": "2026-08-29",
    "command": "glow -w <width> <file.md>",
    "desc": "glow renders Markdown directly in the terminal with themes, word-wrap, and pager support. It is fully non-interactive when output is piped or a file argument is given, making it a clean way to pretty-print READMEs, release notes, and issue bodies to styled terminal text from a subprocess.",
    "endpoints": {
      "/auto/glow/info": "Feature metadata, install status, version",
      "/auto/glow/ping": "Health check",
      "/auto/glow/render": "POST - render a Markdown string or file to styled terminal text",
      "/auto/glow/render_file": "POST - render a Markdown file by path"
    },
    "exe": "glow",
    "install": {
      "scoop": "scoop install glow",
      "winget": "winget install charmbracelet.glow"
    },
    "repo": "charmbracelet/glow",
    "stars": 27109,
    "url": "https://github.com/charmbracelet/glow"
  },
  "gum": {
    "added": "2026-08-30",
    "command": "gum style --foreground 212 'Hello'",
    "desc": "gum is Charm's toolkit for building glamorous shell scripts: style, format, join, choose, and more. Its style and format commands are fully non-interactive and subprocess-callable, making it ideal for rendering styled terminal text, Go templates, Markdown, and named emojis from a server process.",
    "endpoints": {
      "/auto/gum/info": "Feature metadata, install status, version",
      "/auto/gum/ping": "Health check",
      "/auto/gum/style": "POST - render styled text (colors, borders, alignment)",
      "/auto/gum/format": "POST - render text via template/markdown/emoji/code"
    },
    "exe": "gum",
    "install": {
      "scoop": "scoop install charm-gum",
      "winget": "winget install charmbracelet.gum"
    },
    "repo": "charmbracelet/gum",
    "stars": 24308,
    "url": "https://github.com/charmbracelet/gum"
  },
  "lsd": {
    "added": "2026-08-30",
    "command": "lsd --tree --depth 3 .",
    "desc": "lsd (LSDeluxe) is a modern, colorized, icon-rich replacement for the Unix ls command, written in Rust. It adds --tree recursive views, git status indicators, and grouped directory listings, all of which are non-interactive and produce clean subprocess output.",
    "endpoints": {
      "/auto/lsd/info": "Feature metadata, install status, version",
      "/auto/lsd/ping": "Health check",
      "/auto/lsd/list": "POST - list a directory (long/hidden/icon/git options)",
      "/auto/lsd/tree": "POST - recursive tree view with depth limit"
    },
    "exe": "lsd",
    "install": {
      "scoop": "scoop install lsd",
      "winget": "winget install lsd-rs.lsd"
    },
    "repo": "lsd-rs/lsd",
    "stars": 16202,
    "url": "https://github.com/lsd-rs/lsd"
  },
  "gitleaks": {
    "added": "2026-08-31",
    "command": "gitleaks dir <path> --report-format json --no-banner",
    "desc": "gitleaks is a SAST tool for detecting hardcoded secrets (passwords, API keys, tokens) in git repositories, directories, files, or stdin. It scans present and past commits, archives, and nested files, emitting JSON, CSV, SARIF or JUnit reports.",
    "endpoints": {
      "/auto/gitleaks/info": "Feature metadata, install status, version",
      "/auto/gitleaks/ping": "Health check",
      "/auto/gitleaks/scan": "POST - scan a directory or git repo for secrets (JSON report)",
      "/auto/gitleaks/stdin": "POST - scan a raw string for secrets"
    },
    "exe": "gitleaks",
    "install": {
      "scoop": "scoop install gitleaks",
      "winget": "winget install Gitleaks.Gitleaks"
    },
    "repo": "gitleaks/gitleaks",
    "stars": 29033,
    "url": "https://github.com/gitleaks/gitleaks"
  },
  "duckdb": {
    "added": "2026-08-31",
    "command": "duckdb -c \"<sql>\" [database]",
    "desc": "DuckDB is an in-process analytical SQL database management system ('SQLite for analytics'). The CLI runs SQL directly against CSV, Parquet, JSON and DuckDB files and emits JSON or CSV results, ideal for scripted data analysis.",
    "endpoints": {
      "/auto/duckdb/info": "Feature metadata, install status, version",
      "/auto/duckdb/ping": "Health check",
      "/auto/duckdb/query": "POST - run a SQL query and return JSON/CSV rows",
      "/auto/duckdb/tables": "POST - list tables/views and columns in a DuckDB file"
    },
    "exe": "duckdb",
    "install": {
      "scoop": "scoop install duckdb",
      "winget": "winget install DuckDB.cli"
    },
    "repo": "duckdb/duckdb",
    "stars": 40852,
    "url": "https://github.com/duckdb/duckdb"
  },
  "dasel": {
    "added": "2026-09-01",
    "command": "dasel -i json '<query>'",
    "desc": "dasel (Data-Select) is a unified query, transform and modify tool for structured data. It reads and writes JSON, YAML, TOML, XML, CSV, INI, HCL and KDL with one selector syntax, so it can extract values, edit config files in place, and convert between formats from a single CLI.",
    "endpoints": {
      "/auto/dasel/info": "Feature metadata, install status, version",
      "/auto/dasel/ping": "Health check",
      "/auto/dasel/query": "POST - select a value or node from structured data",
      "/auto/dasel/modify": "POST - modify a value in place and return the full document",
      "/auto/dasel/convert": "POST - convert data between supported formats"
    },
    "exe": "dasel",
    "install": {
      "scoop": "scoop install dasel",
      "choco": "choco install dasel",
      "go": "go install github.com/tomwright/dasel/v3/cmd/dasel@latest"
    },
    "repo": "TomWright/dasel",
    "stars": 8030,
    "url": "https://github.com/TomWright/dasel"
  },
  "age": {
    "added": "2026-09-01",
    "command": "age -r <recipient> -o out.age in.txt",
    "desc": "age is a simple, modern and secure file encryption tool (X25519 + ChaCha20-Poly1305). It encrypts and decrypts files and streams to recipient public keys, and age-keygen generates identities. Ideal for secure file transfer and secret handling in automation pipelines.",
    "endpoints": {
      "/auto/age/info": "Feature metadata, install status, version",
      "/auto/age/ping": "Health check",
      "/auto/age/keygen": "POST - generate a new X25519 identity (public + secret key)",
      "/auto/age/encrypt": "POST - encrypt data to one or more recipient public keys",
      "/auto/age/decrypt": "POST - decrypt data with a secret key identity",
      "/auto/age/pubkey": "POST - derive the public key from a secret key identity"
    },
    "exe": "age",
    "install": {
      "winget": "winget install FiloSottile.age",
      "choco": "choco install age"
    },
    "repo": "FiloSottile/age",
    "stars": 23388,
    "url": "https://github.com/FiloSottile/age"
  },
  "aria2": {
    "added": "2026-09-02",
    "command": "aria2c [options] <url|torrent|metalink>",
    "desc": "aria2 is a lightweight multi-protocol & multi-source command-line download utility (HTTP/HTTPS, FTP, SFTP, BitTorrent, Metalink). It maximizes download speed with segmented, parallel, multi-source transfers (up to 16 connections) and can be driven non-interactively or via JSON-RPC. Ideal for CoAgent to run high-speed downloads, resume interrupted transfers, and inspect torrent/metalink file listings.",
    "endpoints": {
      "/auto/aria2/info": "Feature metadata, install status, version",
      "/auto/aria2/ping": "Health check",
      "/auto/aria2/download": "POST - download URLs/torrent/metalink to a directory with segmented parallel connections",
      "/auto/aria2/files": "POST - list files inside a torrent or metalink"
    },
    "exe": "aria2c",
    "install": {
      "winget": "winget install aria2.aria2",
      "scoop": "scoop install aria2",
      "choco": "choco install aria2"
    },
    "repo": "aria2/aria2",
    "stars": 41898,
    "url": "https://github.com/aria2/aria2"
  },
  "croc": {
    "added": "2026-09-02",
    "command": "croc send <file>  /  croc --yes <code>",
    "desc": "croc is a tool for easily and securely transferring files and folders between computers via a relay server with end-to-end encryption (PAKE) and a human-friendly code phrase instead of IP addresses or port forwarding. Ideal for CoAgent to move files between machines (desktop, laptop, phone) without exposing ports.",
    "endpoints": {
      "/auto/croc/info": "Feature metadata, install status, version",
      "/auto/croc/ping": "Health check",
      "/auto/croc/send": "POST - send a file/folder or raw text, returning or accepting a code phrase",
      "/auto/croc/receive": "POST - receive a transfer using a code phrase"
    },
    "exe": "croc",
    "install": {
      "winget": "winget install schollz.croc",
      "scoop": "scoop install croc",
      "choco": "choco install croc"
    },
    "repo": "schollz/croc",
    "stars": 40200,
    "url": "https://github.com/schollz/croc"
  },
  "fastfetch": {
    "added": "2026-09-03",
    "command": "fastfetch --format json --logo none",
    "desc": "fastfetch is a maintained, feature-rich system information tool (the actively developed successor to neofetch). Detects OS, kernel, CPU, GPU, memory, disk, battery, display and more, output as ANSI art or machine-readable JSON. Useful for CoAgent to snapshot the hardware and OS of the machine it runs on.",
    "endpoints": {
      "/auto/fastfetch/info": "Feature metadata, install status, version",
      "/auto/fastfetch/ping": "Health check",
      "/auto/fastfetch/system": "GET - full system/hardware snapshot as parsed JSON",
      "/auto/fastfetch/raw": "GET - raw fastfetch text output with logo disabled"
    },
    "exe": "fastfetch",
    "install": {
      "winget": "winget install Fastfetch-cli.Fastfetch",
      "scoop": "scoop install fastfetch",
      "choco": "choco install fastfetch"
    },
    "repo": "fastfetch-cli/fastfetch",
    "stars": 24503,
    "url": "https://github.com/fastfetch-cli/fastfetch"
  },
  "scoop": {
    "added": "2026-09-03",
    "command": "scoop list  /  scoop search <app>  /  scoop install <app>",
    "desc": "Scoop is a command-line installer for Windows that installs programs in portable, isolated user-space locations (no admin/UAC, no registry pollution). The standard way to install most of CoAgent's CLI auto-routes (fastfetch, eza, ripgrep, etc.) via shims on PATH. Lets CoAgent install, search and update CLI tools non-interactively.",
    "endpoints": {
      "/auto/scoop/info": "Feature metadata, install status, version",
      "/auto/scoop/ping": "Health check",
      "/auto/scoop/list": "GET - list locally installed Scoop apps",
      "/auto/scoop/search": "POST - search Scoop buckets for a package",
      "/auto/scoop/install": "POST - install an app via Scoop",
      "/auto/scoop/update": "POST - update Scoop and/or a specific app"
    },
    "exe": "scoop",
    "candidates": ["C:/Users/*/scoop/shims/scoop.cmd"],
    "install": {
      "manual": "Set-ExecutionPolicy RemoteSigned -Scope CurrentUser; Invoke-RestMethod https://get.scoop.sh | Invoke-Expression",
      "winget": "winget install Scoop.Scoop"
    },
    "repo": "ScoopInstaller/Scoop",
    "stars": 24624,
    "url": "https://github.com/ScoopInstaller/Scoop"
  },
  "gh": {
    "added": "2026-09-04",
    "command": "gh issue list / gh issue create / gh release create / gh run <args>",
    "desc": "GitHub's official command-line tool. Manage issues, pull requests, releases, repos and the GitHub API directly from CoAgent. Machine-readable output via --json flags; drives the self-improvement pipeline (file/close issues, cut releases) without a browser. Requires `gh auth login` once (or GH_TOKEN env).",
    "endpoints": {
      "/auto/gh/info": "Feature metadata, install status, version",
      "/auto/gh/ping": "Health check",
      "/auto/gh/run": "POST - run an arbitrary gh command and return its JSON output",
      "/auto/gh/issues": "POST - list issues for a repo (--json)",
      "/auto/gh/issue/create": "POST - create a GitHub issue",
      "/auto/gh/release/create": "POST - create a GitHub release"
    },
    "exe": "gh",
    "candidates": [
      "C:/Program Files/GitHub CLI/gh.exe",
      "C:/Program Files (x86)/GitHub CLI/gh.exe",
      "C:/Users/*/AppData/Local/Programs/GitHub CLI/gh.exe"
    ],
    "install": {
      "winget": "winget install --id GitHub.cli",
      "scoop": "scoop install gh"
    },
    "repo": "cli/cli",
    "stars": 46148,
    "url": "https://github.com/cli/cli"
  },
  "7z": {
    "added": "2026-09-04",
    "command": "7z a archive files / 7z x archive -o<dir> / 7z l archive / 7z t archive",
    "desc": "7-Zip file archiver with a high compression ratio. Create, list, extract and test 7z/zip/rar/tar/gz and dozens of other formats. Fills the archive-handling gap in CoAgent's file operations; fully non-interactive via CLI flags.",
    "endpoints": {
      "/auto/7z/info": "Feature metadata, install status, version",
      "/auto/7z/ping": "Health check",
      "/auto/7z/list": "POST - list archive contents (7z l -slt)",
      "/auto/7z/extract": "POST - extract an archive to a directory (7z x)",
      "/auto/7z/create": "POST - create an archive from files/dirs (7z a)",
      "/auto/7z/test": "POST - test archive integrity (7z t)"
    },
    "exe": "7z",
    "candidates": [
      "C:/Program Files/7-Zip/7z.exe",
      "C:/Program Files (x86)/7-Zip/7z.exe",
      "C:/Users/*/scoop/apps/7zip/current/7z.exe"
    ],
    "install": {
      "winget": "winget install --id 7zip.7zip",
      "scoop": "scoop install 7zip"
    },
    "repo": "ip7z/7zip",
    "stars": 3838,
    "url": "https://github.com/ip7z/7zip"
  },
  "monolith": {
    "added": "2026-09-05",
    "command": "monolith <url> -o page.html  /  monolith <url> -I -j -i -c",
    "desc": "monolith bundles any web page into a single self-contained HTML file, embedding CSS, images, fonts and JS as data URLs so the page renders exactly as it did online even with no network. Ideal for CoAgent to snapshot/archive a page after browser navigation, replacing manual 'save page as' with a reproducible one-file capture.",
    "endpoints": {
      "/auto/monolith/info": "Feature metadata, install status, version",
      "/auto/monolith/ping": "Health check",
      "/auto/monolith/save": "POST - archive a URL into a single self-contained HTML file",
      "/auto/monolith/raw": "POST - archive a URL and return the HTML inline"
    },
    "exe": "monolith",
    "install": {
      "winget": "winget install --id=Y2Z.Monolith -e",
      "scoop": "scoop install main/monolith",
      "choco": "choco install monolith"
    },
    "repo": "Y2Z/monolith",
    "stars": 15465,
    "url": "https://github.com/Y2Z/monolith",
    "version_flag": "-V"
  },
  "nuclei": {
    "added": "2026-09-05",
    "command": "nuclei -u <target> -severity high,critical -jsonl",
    "desc": "nuclei is a fast, template-driven vulnerability scanner (DAST) that probes HTTP/DNS/TCP/SSL/websocket targets against a community library of thousands of CVE, misconfiguration and exposure templates, emitting machine-readable JSONL findings. Ideal for CoAgent to run on-demand security scans of a URL/host and return parsed results.",
    "endpoints": {
      "/auto/nuclei/info": "Feature metadata, install status, version",
      "/auto/nuclei/ping": "Health check",
      "/auto/nuclei/scan": "POST - scan a target (URL/host/IP) and return parsed JSON findings",
      "/auto/nuclei/update_templates": "POST - update the nuclei template library to latest"
    },
    "exe": "nuclei",
    "install": {
      "go": "go install -v github.com/projectdiscovery/nuclei/v3/cmd/nuclei@latest",
      "binary": "download from https://github.com/projectdiscovery/nuclei/releases"
    },
    "repo": "projectdiscovery/nuclei",
    "stars": 31027,
    "url": "https://github.com/projectdiscovery/nuclei",
    "version_flag": "-version"
  },
  "tesseract": {
    "added": "2026-09-06",
    "command": "tesseract <image> stdout -l eng --psm 3",
    "desc": "Tesseract is the de-facto open-source OCR engine. It extracts text from images (PNG/JPEG/TIFF/etc.) into stdout or a file, supports 100+ languages and page-segmentation modes. Ideal for CoAgent to turn screenshots, scanned documents, or camera captures into searchable text for downstream processing.",
    "endpoints": {
      "/auto/tesseract/info": "Feature metadata, install status, version",
      "/auto/tesseract/ping": "Health check",
      "/auto/tesseract/ocr": "POST - OCR an image file (path or base64) and return extracted text",
      "/auto/tesseract/langs": "GET - list installed language packs"
    },
    "exe": "tesseract.exe",
    "candidates": [
      "C:/Program Files/Tesseract-OCR/tesseract.exe",
      "C:/Program Files (x86)/Tesseract-OCR/tesseract.exe",
      "C:/Users/*/scoop/apps/tesseract/current/tesseract.exe"
    ],
    "install": {
      "winget": "winget install --id=UB-Mannheim.TesseractOCR -e",
      "scoop": "scoop install tesseract"
    },
    "repo": "tesseract-ocr/tesseract",
    "stars": 76358,
    "url": "https://github.com/tesseract-ocr/tesseract"
  },
  "cloudflared": {
    "added": "2026-09-06",
    "command": "cloudflared tunnel --url http://localhost:<port>",
    "desc": "cloudflared is the Cloudflare Tunnel client. It exposes local services to the internet over an outbound-only connection (no firewall or port-forwarding), including zero-config TryCloudflare quick tunnels that hand you a public HTTPS URL instantly. Ideal for CoAgent to publish a local web service, camera feed, or dashboard to a shareable URL without an ngrok account.",
    "endpoints": {
      "/auto/cloudflared/info": "Feature metadata, install status, version",
      "/auto/cloudflared/ping": "Health check",
      "/auto/cloudflared/tunnels": "GET - list named tunnels configured on this machine",
      "/auto/cloudflared/quick": "POST - start a TryCloudflare quick tunnel and return its public URL"
    },
    "exe": "cloudflared.exe",
    "install": {
      "winget": "winget install --id=Cloudflare.cloudflared -e",
      "scoop": "scoop install cloudflared"
    },
    "repo": "cloudflare/cloudflared",
    "stars": 15527,
    "url": "https://github.com/cloudflare/cloudflared"
  },
  "dufs": {
    "added": "2026-09-07",
    "command": "dufs <dir> -b 127.0.0.1 -p <port> [-A]",
    "desc": "dufs is a single-binary file server: it serves a directory over HTTP with static serving, upload, delete, search, WebDAV and optional basic auth. Ideal for CoAgent to turn any folder into a shareable or writable URL in one command.",
    "endpoints": {
      "/auto/dufs/info": "Feature metadata, install status, version",
      "/auto/dufs/ping": "Health check",
      "/auto/dufs/serve": "POST - serve a directory over HTTP and return its URL"
    },
    "exe": "dufs.exe",
    "install": {
      "winget": "winget install --id=sigoden.Dufs -e",
      "scoop": "scoop install dufs"
    },
    "repo": "sigoden/dufs",
    "stars": 10704,
    "url": "https://github.com/sigoden/dufs"
  },
  "pdfcpu": {
    "added": "2026-09-07",
    "command": "pdfcpu info <file> | pdfcpu merge <out> <in...> | pdfcpu optimize <in> [out]",
    "desc": "pdfcpu is a Go command-line PDF processor: validate, split, merge, extract pages, optimize (shrink), encrypt, watermark and inspect PDFs. Ideal for CoAgent to manipulate PDF documents headlessly without a GUI.",
    "endpoints": {
      "/auto/pdfcpu/info": "Feature metadata, install status, version",
      "/auto/pdfcpu/ping": "Health check",
      "/auto/pdfcpu/validate": "POST - validate and inspect a PDF (metadata as JSON)",
      "/auto/pdfcpu/merge": "POST - merge multiple PDFs into one",
      "/auto/pdfcpu/optimize": "POST - optimize a PDF to shrink its file size"
    },
    "exe": "pdfcpu.exe",
    "candidates": ["C:/Program Files/pdfcpu/pdfcpu.exe"],
    "install": {
      "winget": "winget install --id=pdfcpu.pdfcpu -e",
      "scoop": "scoop install pdfcpu"
    },
    "repo": "pdfcpu/pdfcpu",
    "stars": 8826,
    "url": "https://github.com/pdfcpu/pdfcpu",
    "version_flag": "version"
  },
  "act": {
    "added": "2026-09-08",
    "command": "act -l | act -W <workflow> -j <job> | act --dryrun",
    "desc": "act runs GitHub Actions workflows locally. List jobs in a workflow, dry-run what would execute, or run jobs against a local Docker/Podman backend — without spending CI minutes or pushing to GitHub. Ideal for testing CoAgent's CI before pushing.",
    "endpoints": {
      "/auto/act/info": "Feature metadata, install status, version",
      "/auto/act/ping": "Health check",
      "/auto/act/list": "GET/POST - list workflows and jobs (act -l)",
      "/auto/act/run": "POST - run a workflow/job locally (or --dryrun)"
    },
    "exe": "act.exe",
    "install": {
      "winget": "winget install --id=nektos.act -e",
      "scoop": "scoop install act",
      "choco": "choco install act-cli"
    },
    "repo": "nektos/act",
    "stars": 71848,
    "url": "https://github.com/nektos/act"
  },
  "bun": {
    "added": "2026-09-08",
    "command": "bun -e <expr> | bun run <file> | bun install",
    "desc": "bun is a fast JavaScript/TypeScript runtime, bundler, test runner and package manager in one. Evaluate inline JS/TS, run script files, install dependencies and bundle code headlessly from a single statically-linked binary — no Node.js install required.",
    "endpoints": {
      "/auto/bun/info": "Feature metadata, install status, version",
      "/auto/bun/ping": "Health check",
      "/auto/bun/eval": "POST - evaluate an inline JS/TS expression (bun -e)",
      "/auto/bun/run": "POST - run a JS/TS script file with args"
    },
    "exe": "bun.exe",
    "install": {
      "winget": "winget install --id=Oven-sh.Bun -e",
      "scoop": "scoop install bun",
      "npm": "npm install -g bun"
    },
    "repo": "oven-sh/bun",
    "stars": 95917,
    "url": "https://github.com/oven-sh/bun"
  }
}
