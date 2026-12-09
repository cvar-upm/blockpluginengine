<!-- SPDX-FileCopyrightText: 2026 Universidad Politécnica de Madrid (UPM) - CVAR-UPM -->
<!-- SPDX-License-Identifier: BSD-3-Clause -->

# Installing BPE from native binaries

These archives contain a merged ROS 2 installation, not Debian or Conda packages.
Use the matching ROS distribution, OS and architecture. Jazzy targets Ubuntu 24.04;
Lyrical targets Ubuntu 26.04. Rebuild dependent plugins when changing BPE builds.

Browse the [native binary downloads](https://cvar-upm.github.io/blockpluginengine/binary/).
The latest directory represents development builds; use an official release directory
when available for reproducibility.

In a Bash shell with ROS installed and rosdep initialized:

```bash
ROS_DISTRO=jazzy
ARCH=$(dpkg --print-architecture)
BASE=https://cvar-upm.github.io/blockpluginengine/binary
BUILD=latest # Or releases/vX.Y.Z
FILE=bpe-$ROS_DISTRO-$ARCH.tar.gz

curl -fSL "$BASE/$ROS_DISTRO/$BUILD/$FILE" -o "$FILE"
curl -fSL "$BASE/$ROS_DISTRO/$BUILD/$FILE.sha256" -o "$FILE.sha256"
sha256sum -c "$FILE.sha256"

# Use a fresh installation directory; do not overlay an older BPE installation.
sudo mkdir /opt/bpe
sudo tar -xzf "$FILE" -C /opt/bpe
cat /opt/bpe/BPE-BUILD-MANIFEST.txt

source /opt/ros/$ROS_DISTRO/setup.bash
rosdep update
rosdep install --from-paths /opt/bpe/share --ignore-src --rosdistro "$ROS_DISTRO" \
    --skip-keys 'bpe_blackboard block_plugin_engine bpe_ros_boundary_plugins' \
    --dependency-types build --dependency-types buildtool \
    --dependency-types build_export --dependency-types buildtool_export \
    --dependency-types exec -y
source /opt/bpe/local_setup.bash
ros2 pkg prefix block_plugin_engine
```

Build your application with colcon in this environment. If running rosdep on the
application, skip the same three BPE keys once the binary underlay is installed.

## Publishing

Run **BPE Binary Artifacts** manually on main to build and validate all four
targets and store a ZIP on the latest writable published release.
For official builds, dispatch on a version tag containing the updated workflow
and scripts, with its writable release already published. Older tags that predate
this infrastructure are not supported by this workflow.
Other branches produce temporary Actions artifacts only.

Run **Publish Distribution Pages** manually on main to reconstruct both the
Conda channels and native binary tree. A missing native bundle is allowed before
the first binary build; corrupt bundles fail publication.
