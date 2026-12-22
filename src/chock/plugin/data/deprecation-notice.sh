# Says once a day, for all old chock plugins together, that they are deprecated. It judges nothing and always exits 0.
exec 2>&-
__SETTINGS__
[ -n "${HOME:-}" ] || exit 0
state="${XDG_STATE_HOME:-$HOME/.local/state}/chock/deprecation/$client"
day=$(date +%Y%m%d) || exit 0
[ -L "$state" ] && exit 0
[ -d "$state" ] || mkdir -p "$state" || exit 0

# Never write through a link: a new file is renamed over the name, which replaces a link and leaves its target alone.
line="$state/$name.plugin"
new="$state/.$name.$$"
(set -C; printf '%s %s %s\n' "$day" "$group" "$turn_on" > "$new") || exit 0
if [ -L "$line" ]; then rm -f "$line" || exit 0; fi
[ -d "$line" ] && exit 0
mv -f "$new" "$line" || exit 0
(set -C; : > "$state/said-$day") || exit 0

own_file() { [ -f "$1" ] && [ ! -L "$1" ]; }

# Every old plugin's hook starts at once: wait until no more of them have written their line.
registered() {
  count=0
  for file in "$state"/*.plugin; do
    own_file "$file" || continue
    read -r on_day rest < "$file" && [ "$on_day" = "$day" ] && count=$((count + 1))
  done
}
registered
for _ in 1 2 3 4 5; do
  before=$count
  sleep 0.5 || sleep 1
  registered
  [ "$count" -eq "$before" ] && break
done

all='' to_chock='' to_guidance='' to_scanners='' to_none='' turn=''
for file in "$state"/*.plugin; do
  own_file "$file" || continue
  read -r on_day to on < "$file" || continue
  [ "$on_day" = "$day" ] || continue
  old=${file##*/}
  old=${old%.plugin}
  case "$old$on" in *[!a-z0-9.-]*) continue ;; esac
  all="${all:+$all, }$old"
  case "$to" in
    chock)
      case ", $turn, " in *", $on, "*) ;; *) turn="${turn:+$turn, }$on" ;; esac
      to_chock=yes ;;
    chock-guidance) to_guidance="${to_guidance:+$to_guidance, }$old" ;;
    chock-scanners) to_scanners="${to_scanners:+$to_scanners, }$old" ;;
    none) to_none="${to_none:+$to_none, }$old" ;;
  esac
done
for file in "$state"/said-*; do
  [ "$file" = "$state/said-$day" ] || rm -f "$file"
done

message="$word_head$all"
[ -n "$to_chock" ] && message="$message$word_chock$turn"
[ -n "$to_guidance" ] && message="$message$word_guidance$to_guidance"
[ -n "$to_scanners" ] && message="$message$word_scanners$to_scanners"
[ -n "$to_none" ] && message="$message$word_none$to_none"
printf '{"systemMessage":"%s%s"}\n' "$message" "$word_tail"
exit 0
