# Fork maintenance

There are three separate checks when updating this project. The local checkout may match the fork while the fork is behind its parent. A running container can still use an older image after both repositories are current.

| Check | What to look for |
| --- | --- |
| Local `master` against `origin/master` | Both commit counts are zero and the working tree is clean. |
| Published fork against `upstream/master` | The second count is zero. Fork-only changes appear in the first count. |
| Running container against the intended build | The revision recorded at build time matches the commit you meant to deploy. |

## Compare the fork with upstream

Run these commands from the repository root. `origin` should point to `alexeynesteruk/docker-transmission-openvpn` and `upstream` to `haugene/docker-transmission-openvpn`.

```sh
git remote -v
```

If a fresh clone has no `upstream` remote, add it once.

```sh
git remote add upstream https://github.com/haugene/docker-transmission-openvpn.git
```

Fetch both remotes before interpreting the counts. Fetching updates the remote references without changing the checked-out files.

```sh
git fetch --no-tags origin
git fetch --no-tags upstream
git status --short --branch
git rev-list --left-right --count master...origin/master
git rev-list --left-right --count origin/master...upstream/master
```

For each comparison the first count belongs to the left side and the second to the right. For example, `4 0` on the last line means the published fork contains four additional commits and has every commit from the parent. GitHub's [live comparison](https://github.com/haugene/docker-transmission-openvpn/compare/master...alexeynesteruk:master) shows the same relationship.

If the second count is positive, review the missing parent commits before merging. Copying individual fixes can preserve behavior while leaving the parent commits outside the fork's history.

```sh
git log --oneline origin/master..upstream/master
git diff --stat origin/master...upstream/master
```

## Verify an update

For a full package refresh, use `docker build --pull --no-cache` for each [image build](https://github.com/alexeynesteruk/docker-transmission-openvpn#build-and-test-this-fork). With Compose, use `docker compose build --pull --no-cache`. This fetches the current base images and reruns the package upgrades and web interface downloads even when the Dockerfiles are unchanged.

After resolving a merge, check that the firewall runs before the daemon starts, that local credentials remain excluded, and that provider and DNS changes keep the tunnel restrictions intact. Run the [isolated outage tests](vpn-networking.md#verify-the-running-service) before deploying network changes.

Run the [image and regression tests](https://github.com/alexeynesteruk/docker-transmission-openvpn#build-and-test-this-fork) for code changes and the [strict documentation build](https://github.com/alexeynesteruk/docker-transmission-openvpn#build-the-documentation) for documentation changes. After pushing, fetch `origin` again and repeat both comparisons. If [GitHub Actions](https://github.com/alexeynesteruk/docker-transmission-openvpn/actions) is enabled, check the commit shown on each run. A previous green run can refer to an older revision, especially when a workflow filters by path.

## Inspect branches and worktrees

The following commands list local branches, branches published by this fork, local worktrees and open pull requests. The final command uses the GitHub CLI. Remote references named `upstream/*` belong to the parent and do not create branches on the fork.

```sh
git branch --list
git ls-remote --heads origin
git worktree list
gh pr list --repo alexeynesteruk/docker-transmission-openvpn --state open
```

## Check the deployment

A Git push changes the repository. To apply a new image, [build and recreate the service](run-container.md#build-and-verify), then [check the running revision](run-container.md#verify-the-deployed-revision) and the [active firewall](vpn-networking.md#verify-the-running-service).

### When the revisions differ

Read `REVISION` from the running container. In a clean checkout of the target branch, compare that commit with `HEAD`. Replace the example hash with the value you recorded.

```sh
deployed=4ad6a67beddc68e74d36796f62b0c4cb446918d4
git diff --name-status "$deployed" HEAD
```

If the only changes are Markdown guides or site configuration, keep the running image. Changes to the Dockerfile, build context or startup scripts warrant a new build. Review Compose, mounted profiles and host-specific changes separately. If the revision is empty or unknown, check the deployment record and image ID before drawing a conclusion.

Record both the source revision and image ID for each deployment. Base tags, package repositories and UI downloads can change between builds of the same commit. A local NAS build can also include changes outside Git.
