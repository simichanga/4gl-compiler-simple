# src/parser/ast_nodes.py
from dataclasses import dataclass, field
from typing import List, Optional, Any

@dataclass
class ASTNode:
    line: int = 0
    column: int = 0
    node_type: str = field(init=False)

    def __post_init__(self):
        self.node_type = self.__class__.__name__

@dataclass
class Program(ASTNode):
    definitions: List['Definition'] = field(default_factory=list)
    main: Optional['MainBlock'] = None

@dataclass
class Definition(ASTNode):
    pass

@dataclass
class VariableDecl(Definition):
    name: str = ""
    type_name: str = ""
    size: Optional[int] = None
    # Array metadata
    is_array: bool = False
    lower_bound: Optional[int] = None
    upper_bound: Optional[int] = None
    # Storage class is inferred from the declaration location (module vs local)


@dataclass
class RecordDef(Definition):
    """AST node for a RECORD definition.

    Example:
        RECORD MyRec
          field1 CHAR(10)
          field2 INTEGER
        END RECORD
    """
    name: str = ""
    fields: List[VariableDecl] = field(default_factory=list)

@dataclass
class FunctionDef(Definition):
    name: str = ""
    params: List[VariableDecl] = field(default_factory=list)
    locals: List[VariableDecl] = field(default_factory=list)
    body: List['Statement'] = field(default_factory=list)
    return_type: Optional[str] = None

@dataclass
class MainBlock(ASTNode):
    locals: List[VariableDecl] = field(default_factory=list)
    body: List['Statement'] = field(default_factory=list)

@dataclass
class Statement(ASTNode):
    pass

@dataclass
class LetStatement(Statement):
    # `variable` may be a simple name or a compound l-value (FieldAccess)
    variable: any = ""
    expression: 'Expression' = None

@dataclass
class DisplayStatement(Statement):
    expressions: List['Expression'] = field(default_factory=list)
    # Optional formatted-mode coordinates
    row: Optional['Expression'] = None
    col: Optional['Expression'] = None

@dataclass
class IfStatement(Statement):
    condition: 'Expression' = None
    then_body: List[Statement] = field(default_factory=list)
    else_body: Optional[List[Statement]] = None

@dataclass
class WhileStatement(Statement):
    condition: 'Expression' = None
    body: List[Statement] = field(default_factory=list)

@dataclass
class ForStatement(Statement):
    variable: str = ""
    start: 'Expression' = None
    end: 'Expression' = None
    body: List[Statement] = field(default_factory=list)

@dataclass
class ReturnStatement(Statement):
    expression: Optional['Expression'] = None

@dataclass
class CallStatement(Statement):
    function: str = ""
    arguments: List['Expression'] = field(default_factory=list)


@dataclass
class PromptStatement(Statement):
    prompts: List['Expression'] = field(default_factory=list)
    variables: List['Expression'] = field(default_factory=list)

@dataclass
class Expression(ASTNode):
    pass

@dataclass
class BinaryOp(Expression):
    left: Expression = None
    operator: str = ""
    right: Expression = None

@dataclass
class UnaryOp(Expression):
    operator: str = ""
    operand: Expression = None

@dataclass
class Literal(Expression):
    value: Any = None
    type_name: str = ""

@dataclass
class Variable(Expression):
    name: str = ""


@dataclass
class FieldAccess(Expression):
    """Represents `base.field` access expressions."""
    base: Expression = None
    field: str = ""


@dataclass
class ArrayAccess(Expression):
    """Represents `base[index]` access expressions."""
    base: Expression = None
    index: Expression = None


@dataclass
class SubstringAccess(Expression):
    """Represents `base[start, end]` substring expressions."""
    base: Expression = None
    start: Expression = None
    end: Expression = None

@dataclass
class FunctionCall(Expression):
    name: str = ""
    arguments: List[Expression] = field(default_factory=list)