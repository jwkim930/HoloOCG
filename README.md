How to add Context Menu:

Add `MenuId` value, register it, add `open_*` method, add action block in `_handle_click`. If it has text input, add to `_INPUT_MENUS + 1` case in `_execute_input_confirm`.