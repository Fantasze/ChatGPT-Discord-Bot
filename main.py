
import os

from dotenv import load_dotenv
import discord

from src.discordBot import DiscordClient, Sender
from src.logger import logger
from src.chatgpt import ChatGPT, DALLE
from src.models import OpenAIModel
from src.memory import Memory
from src.server import keep_alive
from src.tetris.manager import TetrisBattleManager
from src.tetris.battle import render_boards

load_dotenv()

models = OpenAIModel(api_key=os.getenv('OPENAI_API'), model_engine=os.getenv('OPENAI_MODEL_ENGINE'))

memory = Memory(system_message=os.getenv('SYSTEM_MESSAGE'))
chatgpt = ChatGPT(models, memory)
dalle = DALLE(models)


def run():
    client = DiscordClient()
    sender = Sender()
    tetris_manager = TetrisBattleManager()

    @client.tree.command(name="chat", description="Have a chat with ChatGPT")
    async def chat(interaction: discord.Interaction, *, message: str):
        user_id = interaction.user.id
        if interaction.user == client.user:
            return
        await interaction.response.defer()
        receive = chatgpt.get_response(user_id, message)
        await sender.send_message(interaction, message, receive)

    @client.tree.command(name="imagine", description="Generate image from text")
    async def imagine(interaction: discord.Interaction, *, prompt: str):
        if interaction.user == client.user:
            return
        await interaction.response.defer()
        image_url = dalle.generate(prompt)
        await sender.send_image(interaction, prompt, image_url)

    @client.tree.command(name="reset", description="Reset ChatGPT conversation history")
    async def reset(interaction: discord.Interaction):
        user_id = interaction.user.id
        logger.info(f"resetting memory from {user_id}")
        try:
            chatgpt.clean_history(user_id)
            await interaction.response.defer(ephemeral=True)
            await interaction.followup.send(f'> Reset ChatGPT conversation history < - <@{user_id}>')
        except Exception as e:
            logger.error(f"Error resetting memory: {e}")
            await interaction.followup.send('> Oops! Something went wrong. <')

    tetris_group = discord.app_commands.Group(name="tetris", description="Play a head-to-head Tetris Battle")

    @tetris_group.command(name="start", description="Start a Tetris Battle with another user")
    async def tetris_start(interaction: discord.Interaction, opponent: discord.User):
        channel_id = interaction.channel_id
        if channel_id is None:
            await interaction.response.send_message('> Tetris Battle can only be used inside a channel.', ephemeral=True)
            return
        if opponent.id == interaction.user.id:
            await interaction.response.send_message('> You need to pick someone else as your opponent.', ephemeral=True)
            return
        if opponent.bot:
            await interaction.response.send_message('> Please select a human opponent.', ephemeral=True)
            return
        try:
            battle = tetris_manager.start_battle(channel_id, interaction.user.id, opponent.id)
        except ValueError as exc:
            await interaction.response.send_message(f'> {exc}', ephemeral=True)
            return
        board = battle.render()
        message = (
            f'> Tetris Battle started between <@{interaction.user.id}> and <@{opponent.id}>!\n'
            f'> It is currently <@{interaction.user.id}>\'s turn.\n'
            '> Use `/tetris move` followed by actions such as `left`, `right`, `rotate`, `soft_drop`, `hard_drop`.\n'
            f'```\n{board}\n```'
        )
        await interaction.response.send_message(message)

    @tetris_group.command(name="move", description="Execute a sequence of actions in the current battle")
    async def tetris_move(interaction: discord.Interaction, *, actions: str):
        channel_id = interaction.channel_id
        if channel_id is None:
            await interaction.response.send_message('> This command can only be used inside a channel.', ephemeral=True)
            return
        context = tetris_manager.get_battle(channel_id)
        if context is None:
            await interaction.response.send_message('> There is no active Tetris Battle in this channel.', ephemeral=True)
            return
        parsed_actions = [action for action in actions.replace(',', ' ').split() if action]
        if not parsed_actions:
            await interaction.response.send_message('> Provide at least one action (e.g. `hard_drop`).', ephemeral=True)
            return
        try:
            result = tetris_manager.play_turn(channel_id, interaction.user.id, parsed_actions)
        except ValueError as exc:
            await interaction.response.send_message(f'> {exc}', ephemeral=True)
            return
        summary_lines = []
        if result.invalid_actions:
            summary_lines.append('> Ignored actions: ' + ', '.join(result.invalid_actions))
        summary_lines.append(f'> Lines cleared: {result.lines_cleared}')
        summary_lines.append(f'> Garbage sent: {result.garbage_sent}')
        if not result.piece_locked:
            summary_lines.append('> The piece is still falling – use `hard_drop` to end your turn.')
        message = '\n'.join(summary_lines)
        try:
            board_view = tetris_manager.render(channel_id)
        except ValueError:
            # The battle has ended; render the last known boards manually.
            if result.player_index == 0:
                board_view = render_boards(result.board, result.opponent_board)
            else:
                board_view = render_boards(result.opponent_board, result.board)
        if result.winner is not None:
            opponent_id = context.opponent_for(interaction.user.id)
            winner_id = opponent_id if opponent_id is not None else interaction.user.id
            message += f"\n> <@{interaction.user.id}> topped out! Winner: <@{winner_id}>"
        elif result.piece_locked and result.next_player is not None:
            next_player_id = context.players[result.next_player]
            message += f"\n> Next turn: <@{next_player_id}>"
        await interaction.response.send_message(f'{message}\n```\n{board_view}\n```')

    @tetris_group.command(name="board", description="Show the current Tetris Battle board")
    async def tetris_board(interaction: discord.Interaction):
        channel_id = interaction.channel_id
        if channel_id is None:
            await interaction.response.send_message('> This command can only be used inside a channel.', ephemeral=True)
            return
        try:
            board_view = tetris_manager.render(channel_id)
        except ValueError as exc:
            await interaction.response.send_message(f'> {exc}', ephemeral=True)
            return
        await interaction.response.send_message(f'```\n{board_view}\n```')

    @tetris_group.command(name="forfeit", description="Leave the current Tetris Battle")
    async def tetris_forfeit(interaction: discord.Interaction):
        channel_id = interaction.channel_id
        if channel_id is None:
            await interaction.response.send_message('> This command can only be used inside a channel.', ephemeral=True)
            return
        context = tetris_manager.get_battle(channel_id)
        if context is None:
            await interaction.response.send_message('> There is no active Tetris Battle to forfeit.', ephemeral=True)
            return
        opponent_id = context.opponent_for(interaction.user.id)
        if opponent_id is None:
            await interaction.response.send_message('> You are not part of the current battle.', ephemeral=True)
            return
        tetris_manager.end_battle(channel_id)
        await interaction.response.send_message(
            f'> <@{interaction.user.id}> forfeited the battle. Winner: <@{opponent_id}>',
        )

    client.tree.add_command(tetris_group)
    client.run(os.getenv('DISCORD_TOKEN'))


if __name__ == '__main__':
    keep_alive()
    run()
