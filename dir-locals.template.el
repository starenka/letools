;;; Directory Local Variables for {{name}}
;;; Installed by `wk init' if absent. Valid as is: `((nil))' does nothing.

((nil . (
  ;; Git forge of the `origin' remote (defuns.el: `sta:forge-type'), used by
  ;; git-link and the issue/PR jump commands. Name the software only; the host
  ;; is read from .git/config. Leave unset for github.com / gitlab.com or any
  ;; host with "github"/"gitlab" in its name (auto-detected).
  ;;
  ;;   github     issues, pulls            (GitHub Enterprise)
  ;;   gitlab     -/issues, -/merge_requests
  ;;   gitea      issues, pulls
  ;;   forgejo    alias of gitea
  ;;   bitbucket  issues, pull-requests
  ;;   sourcehut  no issue/PR pages (todo.sr.ht is a separate host)
  ;;
  ;; One file in a directory holding many repos covers them all
  ;; (/www/vitek/.dir-locals.el sets forgejo for every vitek repo).
  ;;
  ;; (sta:forge-type . forgejo)
  )))
