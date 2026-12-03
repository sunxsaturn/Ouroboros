# >>> Ouroboros managed Zsh configuration >>>
# Offline defaults; existing user configuration outside this block is preserved.
umask 077

HISTFILE="${XDG_STATE_HOME:-$HOME/.local/state}/zsh/history"
HISTSIZE=10000
SAVEHIST=10000
mkdir -p -- "${HISTFILE:h}" "${XDG_CACHE_HOME:-$HOME/.cache}/zsh" 2>/dev/null

setopt APPEND_HISTORY
setopt HIST_IGNORE_DUPS
setopt HIST_SAVE_NO_DUPS
setopt HIST_REDUCE_BLANKS
setopt SHARE_HISTORY
setopt AUTO_CD
setopt INTERACTIVE_COMMENTS
setopt NO_BEEP

autoload -Uz compinit
compinit -C -d "${XDG_CACHE_HOME:-$HOME/.cache}/zsh/zcompdump"

# Built-in Ouroboros prompt theme; no Oh My Zsh, network access or plugins required.
autoload -Uz colors && colors
autoload -Uz vcs_info
zstyle ':vcs_info:git:*' formats '%F{magenta}(%b)%f'
zstyle ':vcs_info:git:*' actionformats '%F{magenta}(%b|%a)%f'
precmd() { vcs_info }
setopt PROMPT_SUBST
PROMPT=$'%F{blue}┌─%f %F{cyan}%n@%m%f %F{blue}%~%f ${vcs_info_msg_0_}\n%F{blue}└─%f%(?..%F{red}✘ %?%f )%F{red}❯%f '

# Show the Arch Linux logo and system summary in every interactive Zsh session.
if command -v fastfetch >/dev/null 2>&1; then
    fastfetch --logo arch
fi

alias ll='ls -lah --color=auto'
alias la='ls -A --color=auto'
alias l='ls -CF --color=auto'
alias ..='cd ..'
alias ...='cd ../..'
alias update='sudo pacman -Syu'
alias settings='gtk-launch org.archhyprland.Settings 2>/dev/null || true'
alias wallpapers='gtk-launch org.archhyprland.Wallpaper 2>/dev/null || true'

bindkey -e
bindkey '^[[A' history-search-backward
bindkey '^[[B' history-search-forward
# <<< Ouroboros managed Zsh configuration <<<
