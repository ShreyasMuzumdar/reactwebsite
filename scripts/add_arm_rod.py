"""Add the short camera rod (details_2025.base_camera) to the turret of a website copy of a rover URDF.
Usage: python add_arm_rod.py <rover-urdf-viewer tools folder> <robot.urdf>   (ROVER_WEB_DETAILS=1 must be set)"""
import sys
sys.path.insert(0, sys.argv[1])
import details_2025 as details
f = sys.argv[2]; s = open(f, encoding='utf-8').read(); rod = details.base_camera()
assert rod, 'ROVER_WEB_DETAILS is not set'
i = s.index('<link name="shoulder"'); j = s.index('</link>', i)
open(f, 'w', encoding='utf-8').write(s[:j] + rod + '  ' + s[j:]); print('camera rod added to the turret')
