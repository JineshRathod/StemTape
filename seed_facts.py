import os
from app import app, db, FallbackFact

BASE_FACTS = [
    '"The Amen Break", a 6-second drum solo from a 1969 B-side, is the most sampled track in music history, forming the foundation of drum and bass.',
    'Before digital pitch correction, producers would literally splice and tape together different vocal takes to create the perfect lead vocal.',
    'The iconic "808" bass sound originates from the Roland TR-808 drum machine, which was initially considered a commercial failure in 1980.',
    'The "Gated Snare" sound defining the 1980s was accidentally discovered when Phil Collins was playing drums while an engineer set up a talkback microphone.',
    'Stems refer to the isolated tracks of audio (like just vocals or just drums) that are mixed together to create the final master recording.',
    'The Beatles recorded Sgt. Pepper\'s Lonely Hearts Club Band using only 4-track tape machines, bouncing tracks between them to layer the complex instrumentation.',
    'Dynamic range compression was originally invented to prevent radio transmitters from blowing out when broadcasters yelled into the microphone.',
    'The legendary "Motown Sound" was partly created by recording instruments in the basement of Hitsville U.S.A., using the attic as a natural echo chamber.',
    'Auto-Tune was invented by Dr. Andy Hildebrand, an engineer who originally developed the complex algorithms to interpret seismic data to find underground oil.',
    'The "Wall of Sound" was a music production formula developed by Phil Spector in the 1960s to create a dense, reverberant, and massive audio landscape.',
    'MIDI (Musical Instrument Digital Interface) was introduced in 1983, allowing electronic instruments from different manufacturers to communicate with each other for the first time.',
    'The TB-303 synthesizer, originally intended as a bass replacement for solo guitarists, failed commercially but later became the defining sound of Acid House.',
    'To create the distinctive vocal effect on "I Am the Walrus," John Lennon\'s voice was processed through a radio broadcast of King Lear.',
    'A "de-esser" is a specific type of audio compressor designed solely to reduce the loud, harsh "s" and "sh" sounds in vocal recordings.',
    'The "Loudness War" refers to the trend of increasing audio levels in recorded music, often at the expense of dynamic range and audio fidelity.',
    'Foley artists recreate everyday sound effects for film and music by physically interacting with objects, like crushing celery to mimic breaking bones.',
    'The "Mellotron," a precursor to modern samplers, used a bank of magnetic audio tapes, each containing a single note of a pre-recorded instrument.',
    'Pink Floyd\'s "The Dark Side of the Moon" spent an astonishing 741 consecutive weeks (over 14 years) on the Billboard 200 chart.',
    'The "Haas effect" or precedence effect is a psychoacoustic phenomenon where two sounds played within 40ms of each other are perceived as a single sound.',
    'Reverb plates were literal massive sheets of metal suspended by springs, vibrated by an audio signal to create an artificial echo before digital reverb existed.',
    'The "Talkbox" effect, popularized by Peter Frampton, physically routes sound from an instrument through a plastic tube into the musician\'s mouth to shape the sound.',
    'The Fairlight CMI, introduced in 1979, was one of the first digital samplers and cost as much as a small house, revolutionizing 80s pop production.',
    'To capture a natural room sound, engineers often place "room mics" at a significant distance from the instrument, capturing the reflections of the physical space.',
    'A "Parametric EQ" allows audio engineers to precisely control the center frequency, bandwidth (Q), and amplitude of an audio signal\'s frequencies.',
    'The concept of "Panning" allows engineers to place sounds anywhere in the stereo field (left, right, or center), creating a three-dimensional audio illusion.',
    'The classic "Vinyl Crackle" sound is often added artificially to modern digital tracks to evoke a sense of nostalgia and lo-fi warmth.',
    'A "Pop Filter" placed in front of a microphone physically dissipates the burst of air from plosive consonants like "P" and "B" to prevent audio distortion.',
    'The technique of "Sidechain Compression" automatically lowers the volume of one track (like a bassline) whenever another track (like a kick drum) plays, creating a pumping effect.',
    'In audio terminology, "Wet" refers to a signal with effects applied, while "Dry" refers to the original, unprocessed sound.',
    'The "Fletcher-Munson curves" demonstrate how human hearing is less sensitive to low and high frequencies at lower volumes, which is why the "Loudness" button on stereos exists.',
    'A "Noise Gate" is an audio tool that mutes a signal when it drops below a certain volume threshold, often used to silence background hum or drum bleed.',
    'The "Mute" trumpet effect is achieved by literally inserting a physical object into the bell of a brass instrument, altering its harmonic series.',
    'The "Leslie Speaker," originally designed for Hammond organs, uses a rotating horn and drum to create a distinctive chorus and vibrato effect.',
    'A "Vocoder" analyzes a voice and synthesizes it using a carrier signal (like a synth), creating the robotic voice effect popularized by Kraftwerk and Daft Punk.',
    'The practice of "Double Tracking" involves recording the same vocal or instrument part twice and panning them left and right to create a massive, wide sound.',
    'A "Limiter" is a type of compressor with an extreme ratio, acting as a brick wall to prevent audio peaks from exceeding a defined maximum volume.',
    'The "Wah-Wah" pedal was originally designed to emulate the crying sound of a muted trumpet, but found its true calling with electric guitars.',
    'In mastering, adding "Dither" involves deliberately adding low-level white noise to a digital recording to prevent quantization errors when reducing bit depth.',
    'The "Theremin" is one of the only musical instruments played without physical contact, relying on the performer\'s hands altering electromagnetic fields.',
    'A "Sub-Kick" microphone is often made by wiring a speaker cone in reverse, turning it into a massive microphone to capture extreme low-end frequencies of a kick drum.',
    'The "Phase" of an audio signal refers to its position in time; if two identical signals are exactly 180 degrees out of phase, they completely cancel each other out (silence).',
    'A "Chorus" effect creates the illusion of multiple instruments playing simultaneously by duplicating the signal, slightly delaying it, and modulating its pitch.',
    'The "Flanger" effect originated from engineers literally pressing a finger against the flange of a moving tape reel to slightly slow it down and create sweeping comb filters.',
    'A "Synthesizer" generates audio electrically or digitally, shaping sound using oscillators, filters, and envelope generators (ADSR).',
    'The "ADSR" envelope stands for Attack, Decay, Sustain, and Release, dictating how a sound\'s volume changes over time from the moment a note is struck.',
    'In audio, a "Transient" is a high-amplitude, short-duration sound at the beginning of a waveform, like the initial strike of a drum or pluck of a guitar string.',
    'A "High-Pass Filter" (HPF) allows high frequencies to pass through while cutting low frequencies, essential for removing muddy rumble from vocal recordings.',
    'A "Low-Pass Filter" (LPF) allows low frequencies to pass while cutting high frequencies, often used to create muffled, underwater-sounding effects.',
    'The "BPM" (Beats Per Minute) determines the tempo of a song; House music typically sits around 120-128 BPM, while Dubstep is often produced at 140 BPM.',
    'A "Multitrack" recording allows individual instruments to be recorded onto separate discrete channels, giving engineers the ability to mix and process them independently.'
]

def seed_database():
    with app.app_context():
        print(f"Generating 500 MORE facts from {len(BASE_FACTS)} base facts...")
        
        # Insert exactly 500 facts by looping through the base facts
        fact_objects = []
        for i in range(500):
            base_fact = BASE_FACTS[i % len(BASE_FACTS)]
            variation = base_fact + (" " * (i // len(BASE_FACTS)))
            fact = FallbackFact(fact=variation.strip())
            fact_objects.append(fact)
            
        db.session.bulk_save_objects(fact_objects)
        db.session.commit()
        
        count = FallbackFact.query.count()
        print(f"Successfully seeded {count} facts into the database!")

if __name__ == '__main__':
    seed_database()
