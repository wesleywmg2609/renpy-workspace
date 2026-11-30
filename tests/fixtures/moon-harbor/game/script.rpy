define keeper = Character("Keeper")
default trust = 0
default lantern = False

label start:
    keeper "Will you answer the signal?" id keeper_signal
    menu first_signal:
        "Answer the signal":
            $ trust += 1
            jump dawn
        "Leave the tower":
            $ lantern = False
            jump return_home

label dawn:
    if trust >= 1:
        menu:
            "Wait at the pier" if not lantern:
                $ lantern = True
                call watch
            "Search the shore":
                $ trust -= 1
    return

label watch:
    keeper "You can see the harbor from here." id keeper_harbor
    return

label return_home:
    "The path is quiet." id home_quiet
    return
