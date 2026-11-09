import pathlib,runpy
parse=runpy.run_path(str(pathlib.Path(__file__).with_name('refresh-physical-profiles.py')))['parse'];url='https://www.tennisexplorer.com/player/a/'
assert parse('<table class="plDetail"><h3>Player</h3>Height / Weight: 182 cm / 80 kg Plays: right</table>',url)[url]=={'heightCm':182,'weightKg':80.0,'hand':'right'}
assert parse('<table class="plDetail"><h3>Player</h3>Plays: left</table>',url)[url]=={'hand':'left'}
assert parse('<table class="plDetail"><h3>Player</h3>Height / Weight: 999 cm / 999 kg</table>',url)=={}
assert parse('<p>Unavailable</p>',url)=={}
print('Physical source fields, left/right, absent data and invalid measurements passed')
