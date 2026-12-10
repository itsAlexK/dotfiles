#!/bin/bash

# install

# sudo -v

# Make sure we’re using the latest Homebrew.
brew update

# Upgrade any already-installed formulae.
brew upgrade

# Save Homebrew’s installed location.
BREW_PREFIX=$(brew --prefix)

#ZSH
brew install zsh
sh -c "$(curl -fsSL https://raw.githubusercontent.com/robbyrussell/oh-my-zsh/master/tools/install.sh)"
sh -c "$(curl -fLo ~/.local/share/nvim/site/autoload/plug.vim --create-dirs https://raw.githubusercontent.com/junegunn/vim-plug/master/plug.vim)"

brew install zsh-autosuggestions
brew install zsh-completions

# Developer stuff

brew install bat
brew install csvkit
brew tap dandavison/delta https://github.com/dandavison/delta
brew install dandavison/delta/git-delta
brew install diff-so-fancy
brew install direnv
brew install fx
brew install fzf
brew install git
brew install grep
brew install jq
brew install lsd
brew install neofetch
brew install nvim
brew install openssh
brew install poetry
brew install postgresql
brew install pyenv
brew install rg
brew install stow
brew install starship
brew install shellcheck
brew install tree
# brew install z
brew install zoxide
brew install atuin
brew install watch
brew install k9s
brew install kubectl
brew install helm
brew install sketchybar
brew install skills
brew install defuddle
brew install herdr

# for sketchybar
brew install lua

(git clone https://github.com/FelixKratz/SbarLua.git /tmp/SbarLua && cd /tmp/SbarLua/ && make install && rm -rf /tmp/SbarLua/)
# keep on the same release as .config/sketchybar/helpers/icon_map.lua
curl -L https://github.com/kvndrsslr/sketchybar-app-font/releases/download/v3.0.45/sketchybar-app-font.ttf -o $HOME/Library/Fonts/sketchybar-app-font.ttf
brew install --cask font-sf-pro

# tiling manager
brew tap koekeishiya/formulae

# brew install yabai
# brew install skhd
brew install kanata

brew tap FelixKratz/formulae
brew install borders

brew install --cask nikitabobko/tap/aerospace
# cask

brew tap caskroom/cask

# brew install --cask alfred
brew install --cask raycast
brew install --cask docker
brew install --cask dropbox
brew install --cask firefox
brew install --cask zen-browser
brew install --cask flux
brew install --cask google-chrome
brew install --cask karabiner-elements
brew install --cask kitty
brew install --cask obsidian
brew install --cask slack
brew install --cask spotify
brew install --cask visual-studio-code
brew install --cask antigravity
brew install --cask vlc
brew install --cask xquartz
brew install --cask vivaldi
# brew install --cask todoist
brew install --cask ticktick
# brew install --cask ghostty
brew install --cask font-hack-nerd-font
brew install --cask cmux

# https://github.com/ekreutz/CornerCal

brew install gemini-cli
